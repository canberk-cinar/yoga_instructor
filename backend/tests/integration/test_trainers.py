"""W6a: trainer application with encrypted documents, admin review, portfolio, member↔trainer messages."""

import io
import uuid
from datetime import UTC, datetime, timedelta

from PIL import Image
from sqlalchemy import update

from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import housekeeping as housekeeping_db
from src.database.models import TrainerApplication, TrainerDocument, UserRole
from src.services.storage import LocalStorage
from tests.factories import erase_archived, make_user

PDF = b"%PDF-1.7\n% a certificate\n"
NATIONAL_ID = "10000000146"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 10, 10)).save(buf, format="PNG")
    return buf.getvalue()


async def _upload(client, headers, kind, data=PDF, ctype="application/pdf", title=None):
    form = {"kind": kind, **({"title": title} if title else {})}
    return await client.post(
        "/api/v1/trainer/application/documents",
        data=form,
        files={"file": (f"{kind}.bin", data, ctype)},
        headers=headers,
    )


def _body(doc_ids, **over):
    return {
        "legal_name": "Elif Kaya", "national_id": NATIONAL_ID, "branches": ["yoga:vinyasa", "kuvvet"],
        "experience_years": 6, "bio": "Altı yıldır bireysel ve grup derslerinde çalışıyorum.", "place": "both",
        "city": "İstanbul", "document_ids": doc_ids, "accept_terms": True, "accept_data": True,
        "accept_conduct": True, **over,
    }  # fmt: skip


async def apply(client, headers) -> list[str]:
    ids = [
        (await _upload(client, headers, "id_front", _png(), "image/png")).json()["document_id"],
        (await _upload(client, headers, "id_back", _png(), "image/png")).json()["document_id"],
        (await _upload(client, headers, "certificate", title="NASM CPT")).json()["document_id"],
    ]
    r = await client.post("/api/v1/trainer/application", json=_body(ids), headers=headers)
    assert r.status_code == 201, r.text
    return ids


async def approved_trainer(client, admin_headers, publish=True):
    user, headers = await make_user()
    await apply(client, headers)
    app_id = (await client.get("/api/v1/admin/trainer-applications", headers=admin_headers)).json()["items"]
    app_id = next(a["application_id"] for a in app_id if a["user_id"] == str(user.user_id))
    await client.post(
        f"/api/v1/admin/trainer-applications/{app_id}/decision", json={"approve": True}, headers=admin_headers
    )
    if publish:
        await client.patch(
            "/api/v1/trainer/profile", json={"published": True, "headline": "Kuvvet ve yoga"}, headers=headers
        )
    return user, headers, app_id


async def test_documents_are_encrypted_and_validated(client):
    user, headers = await make_user()
    fake = await _upload(client, headers, "certificate", b"<html>not a pdf</html>", "application/pdf")
    assert fake.status_code == 422
    ok = await _upload(client, headers, "certificate", title="Yoga Alliance RYT-200")
    assert ok.status_code == 201 and ok.json()["title"] == "Yoga Alliance RYT-200"
    files = list((get_settings().private_storage_dir / "trainer" / str(user.user_id)).rglob("*.enc"))
    assert len(files) == 1 and b"%PDF" not in files[0].read_bytes()  # ciphertext on disk

    _, other = await make_user()
    doc = ok.json()["document_id"]
    assert (await client.delete(f"/api/v1/trainer/application/documents/{doc}", headers=other)).status_code == 404
    assert (await client.delete(f"/api/v1/trainer/application/documents/{doc}", headers=headers)).status_code == 204
    assert not files[0].exists()


async def test_application_rules(client):
    _, headers = await make_user()
    cert = (await _upload(client, headers, "certificate")).json()["document_id"]
    missing_id = await client.post("/api/v1/trainer/application", json=_body([cert, cert, cert]), headers=headers)
    assert missing_id.status_code == 422  # both ID sides are required
    bad_id = await client.post(
        "/api/v1/trainer/application", json=_body([cert] * 3, national_id="10000000147"), headers=headers
    )
    assert bad_id.status_code == 422
    bad_branch = await client.post(
        "/api/v1/trainer/application", json=_body([cert] * 3, branches=["kungfu"]), headers=headers
    )
    assert bad_branch.status_code == 422
    no_terms = await client.post(
        "/api/v1/trainer/application", json=_body([cert] * 3, accept_terms=False), headers=headers
    )
    assert no_terms.status_code == 422

    await apply(client, headers)
    assert (await client.get("/api/v1/me", headers=headers)).json()["trainer"]["status"] == "pending"
    again = await _upload(client, headers, "certificate")
    assert again.status_code == 201
    second = await client.post(
        "/api/v1/trainer/application", json=_body([again.json()["document_id"]] * 3), headers=headers
    )
    assert second.status_code in (409, 422)


async def test_admin_review_approve_publish_and_list(client):
    _, admin = await make_user(role=UserRole.admin)
    _, member = await make_user()
    user, headers = await make_user()
    await apply(client, headers)
    assert (await client.get("/api/v1/admin/trainer-applications", headers=member)).status_code == 403

    items = (await client.get("/api/v1/admin/trainer-applications", headers=admin)).json()["items"]
    app_id = next(a["application_id"] for a in items if a["user_id"] == str(user.user_id))
    detail = (await client.get(f"/api/v1/admin/trainer-applications/{app_id}", headers=admin)).json()
    assert detail["national_id"] == NATIONAL_ID and len(detail["documents"]) == 3
    cert = next(d for d in detail["documents"] if d["kind"] == "certificate")
    opened = await client.get(
        f"/api/v1/admin/trainer-applications/{app_id}/documents/{cert['document_id']}", headers=admin
    )
    assert opened.content == PDF and opened.headers["cache-control"] == "no-store"

    decided = await client.post(
        f"/api/v1/admin/trainer-applications/{app_id}/decision", json={"approve": True}, headers=admin
    )
    assert decided.json()["status"] == "approved"
    again = await client.post(
        f"/api/v1/admin/trainer-applications/{app_id}/decision", json={"approve": False}, headers=admin
    )
    assert again.status_code == 409
    me = (await client.get("/api/v1/me", headers=headers)).json()
    assert me["trainer"] == {"status": "approved", "reason": None, "submitted_at": None, "published": False}
    titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=headers)).json()]
    assert "Hoca başvurun onaylandı" in titles

    # unpublished: hidden from members, visible to the owner (preview)
    tid = str(user.user_id)
    assert (await client.get(f"/api/v1/trainers/{tid}", headers=member)).status_code == 404
    own = (await client.get(f"/api/v1/trainers/{tid}", headers=headers)).json()
    assert own["certificates"] == ["NASM CPT"] and own["branches"] == ["yoga:vinyasa", "kuvvet"]

    buf = io.BytesIO()
    Image.new("RGB", (60, 60), (1, 2, 3)).save(buf, format="JPEG")
    photo = await client.put(
        "/api/v1/trainer/profile/photo", files={"file": ("p.jpg", buf.getvalue(), "image/jpeg")}, headers=headers
    )
    assert photo.json()["has_photo"] is True
    await client.patch("/api/v1/trainer/profile", json={"published": True}, headers=headers)
    assert (await client.get(f"/api/v1/trainers/{tid}/photo", headers=member)).headers["content-type"] == "image/jpeg"
    listed = (await client.get("/api/v1/trainers?branch=yoga", headers=member)).json()
    assert tid in [t["user_id"] for t in listed]
    assert tid not in [
        t["user_id"] for t in (await client.get("/api/v1/trainers?branch=pilates", headers=member)).json()
    ]
    assert (await client.get("/api/v1/trainers?branch=nope", headers=member)).status_code == 422


async def test_rejection_allows_a_new_application(client):
    _, admin = await make_user(role=UserRole.admin)
    user, headers = await make_user()
    await apply(client, headers)
    items = (await client.get("/api/v1/admin/trainer-applications", headers=admin)).json()["items"]
    app_id = next(a["application_id"] for a in items if a["user_id"] == str(user.user_id))
    await client.post(f"/api/v1/admin/trainer-applications/{app_id}/decision",
                      json={"approve": False, "reason": "Sertifika okunmuyor"}, headers=admin)  # fmt: skip
    status = (await client.get("/api/v1/trainer/status", headers=headers)).json()
    assert status["status"] == "rejected" and status["reason"] == "Sertifika okunmuyor"
    await apply(client, headers)
    assert (await client.get("/api/v1/trainer/status", headers=headers)).json()["status"] == "pending"


async def test_messages_between_member_and_trainer(client):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_headers, _ = await approved_trainer(client, admin)
    _, m_headers = await make_user()
    _, stranger = await make_user()
    tid = str(trainer.user_id)

    conv = (await client.post("/api/v1/conversations", json={"trainer_id": tid}, headers=m_headers)).json()
    same = (await client.post("/api/v1/conversations", json={"trainer_id": tid}, headers=m_headers)).json()
    assert conv["conversation_id"] == same["conversation_id"] and conv["role"] == "member"
    assert (await client.post("/api/v1/conversations", json={"trainer_id": tid}, headers=t_headers)).status_code == 422
    cid = conv["conversation_id"]

    sent = await client.post(
        f"/api/v1/conversations/{cid}/messages", json={"body": "  Merhaba hocam  "}, headers=m_headers
    )
    assert sent.status_code == 201 and sent.json()["body"] == "Merhaba hocam"
    assert (await client.get("/api/v1/conversations/unread-count", headers=m_headers)).json() == {"unread": 0}
    assert (await client.get("/api/v1/conversations/unread-count", headers=t_headers)).json() == {"unread": 1}
    t_list = (await client.get("/api/v1/conversations", headers=t_headers)).json()
    assert t_list[0]["role"] == "trainer" and t_list[0]["unread"] and t_list[0]["last_body"] == "Merhaba hocam"

    await client.post(f"/api/v1/conversations/{cid}/messages", json={"body": "Merhaba!"}, headers=t_headers)
    msgs = (await client.get(f"/api/v1/conversations/{cid}/messages", headers=m_headers)).json()
    assert [(m["mine"], m["body"]) for m in msgs] == [(True, "Merhaba hocam"), (False, "Merhaba!")]
    await client.post(f"/api/v1/conversations/{cid}/read", headers=m_headers)
    assert (await client.get("/api/v1/conversations/unread-count", headers=m_headers)).json() == {"unread": 0}

    assert (await client.get(f"/api/v1/conversations/{cid}/messages", headers=stranger)).status_code == 404
    assert (
        await client.post(f"/api/v1/conversations/{cid}/messages", json={"body": "x"}, headers=stranger)
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/conversations/{cid}/messages", json={"body": "   "}, headers=m_headers)
    ).status_code == 422
    export = (await client.get("/api/v1/me/export", headers=m_headers)).json()
    assert [(m["mine"], m["body"]) for m in export["messages"][0]["messages"]] == [
        (True, "Merhaba hocam"),
        (False, "Merhaba!"),
    ]


async def test_unpublished_trainer_cannot_be_messaged(client):
    _, admin = await make_user(role=UserRole.admin)
    trainer, _, _ = await approved_trainer(client, admin, publish=False)
    _, m_headers = await make_user()
    r = await client.post("/api/v1/conversations", json={"trainer_id": str(trainer.user_id)}, headers=m_headers)
    assert r.status_code == 404


async def test_housekeeping_purges_id_after_retention_and_stale_drafts(client):
    _, admin = await make_user(role=UserRole.admin)
    user, headers, app_id = await approved_trainer(client, admin, publish=False)
    draft = (await _upload(client, headers, "certificate")).json()["document_id"]
    async with SessionLocal() as db:
        await db.execute(update(TrainerApplication).where(TrainerApplication.application_id == uuid.UUID(app_id))
                         .values(decided_at=datetime.now(UTC) - timedelta(days=31)))  # fmt: skip
        await db.execute(update(TrainerDocument).where(TrainerDocument.document_id == uuid.UUID(draft))
                         .values(created_at=datetime.now(UTC) - timedelta(days=2)))  # fmt: skip
        await db.commit()
    root = get_settings().private_storage_dir / "trainer" / str(user.user_id)
    before = len(list(root.rglob("*.enc")))
    removed = await housekeeping_db.run_once(LocalStorage(get_settings().private_storage_dir))
    assert removed["trainer_documents"] >= 3
    assert len(list(root.rglob("*.enc"))) == before - 3  # two ID images + the stale draft; the certificate stays
    detail = (await client.get(f"/api/v1/admin/trainer-applications/{app_id}", headers=admin)).json()
    assert detail["national_id"] is None and [d["kind"] for d in detail["documents"]] == ["certificate"]
    profile = (await client.get("/api/v1/trainer/profile", headers=headers)).json()
    assert profile["certificates"] == ["NASM CPT"]


async def test_account_deletion_removes_trainer_files(client):
    _, admin = await make_user(role=UserRole.admin)
    user, headers, _ = await approved_trainer(client, admin)
    root = get_settings().private_storage_dir / "trainer" / str(user.user_id)
    assert root.exists()
    r = await client.delete("/api/v1/me", headers=headers)
    assert r.status_code == 200, r.text
    assert root.exists()  # archived, not erased yet
    await erase_archived(client, user.user_id)
    assert not root.exists()


async def test_missing_photo_file_is_a_404_not_a_500(client):
    from src.database.models import TrainerProfile

    _, admin = await make_user(role=UserRole.admin)
    trainer, _, _ = await approved_trainer(client, admin)
    async with SessionLocal() as db:
        await db.execute(
            update(TrainerProfile)
            .where(TrainerProfile.user_id == trainer.user_id)
            .values(photo_key="trainer/x/gone.jpg")
        )
        await db.commit()
    _, member = await make_user()
    assert (await client.get(f"/api/v1/trainers/{trainer.user_id}/photo", headers=member)).status_code == 404
