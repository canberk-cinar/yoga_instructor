"""W9a: ready-made library (synced at startup), own lessons, assistant, animations, review, class link."""

from datetime import UTC, datetime, timedelta

from src.database.models import UserRole
from tests.factories import make_user
from tests.integration.test_trainers import approved_trainer


async def test_library_is_for_trainers_and_filters(client):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    _, member = await make_user()
    assert (await client.get("/api/v1/lessons/library", headers=member)).status_code == 403
    lib = (await client.get("/api/v1/lessons/library?branch=yoga&limit=50", headers=t_h)).json()
    assert lib["total"] == 12 and lib["counts"]["yoga"] == 12 and len(lib["counts"]) == 21
    assert all(i["library"] and i["status"] in ("draft", "approved") for i in lib["items"])
    short = (await client.get("/api/v1/lessons/library?branch=kuvvet&max_minutes=30", headers=t_h)).json()
    assert short["items"] and all(i["minutes"] <= 30 for i in short["items"])
    hatha = (await client.get("/api/v1/lessons/library?q=Hatha", headers=t_h)).json()
    assert hatha["items"] and all("Hatha" in i["title"] for i in hatha["items"])
    # super admin (all perms) can browse as a content admin
    assert (await client.get("/api/v1/lessons/library", headers=admin)).status_code == 200


async def test_copy_edit_and_attach_to_a_class(client):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    lib = (await client.get("/api/v1/lessons/library?branch=yoga", headers=t_h)).json()["items"]
    src = lib[0]
    copy = (await client.post(f"/api/v1/lessons/{src['lesson_id']}/copy", headers=t_h)).json()
    assert copy["owned"] and copy["based_on"] == src["lesson_id"] and copy["status"] == "private"
    blocks = copy["blocks"]
    blocks[1]["moves"].append({"name": "Pigeon", "dose": "60 sn her yan"})
    edited = (
        await client.patch(
            f"/api/v1/trainer/lessons/{copy['lesson_id']}",
            json={"title": "Benim akışım", "blocks": blocks},
            headers=t_h,
        )
    ).json()
    assert edited["title"] == "Benim akışım" and edited["blocks"][1]["moves"][-1]["name"] == "Pigeon"
    # another trainer cannot see or change it
    _, other_h, _ = await approved_trainer(client, admin)
    assert (await client.get(f"/api/v1/lessons/{copy['lesson_id']}", headers=other_h)).status_code == 404
    assert (
        await client.patch(f"/api/v1/trainer/lessons/{copy['lesson_id']}", json={"title": "x x x"}, headers=other_h)
    ).status_code == 404

    at = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0).isoformat()
    cls = (await client.post("/api/v1/trainer/classes", json={"title": "Akış", "branch": "yoga", "mode": "online", "starts_at": at,
                                                             "minutes": 60, "capacity": 5, "min_participants": 1, "price": 0,
                                                             "lesson_id": copy["lesson_id"]}, headers=t_h)).json()  # fmt: skip
    assert cls["lesson_id"] == copy["lesson_id"]
    bad = await client.post("/api/v1/trainer/classes", json={"title": "Akış", "branch": "yoga", "mode": "online", "starts_at": at,
                                                            "minutes": 60, "capacity": 5, "min_participants": 1, "price": 0,
                                                            "lesson_id": copy["lesson_id"]}, headers=other_h)  # fmt: skip
    assert bad.status_code == 404
    assert (await client.delete(f"/api/v1/trainer/lessons/{copy['lesson_id']}", headers=t_h)).status_code == 204


async def test_assistant_analyses_suggests_and_drafts(client):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    empty = (
        await client.post("/api/v1/trainer/assistant", json={"message": "Derslerimi analiz et"}, headers=t_h)
    ).json()
    assert empty["lessons_seen"] == 0 and empty["text"].startswith("Henüz kayıtlı dersin yok")
    lib = (await client.get("/api/v1/lessons/library?branch=kuvvet", headers=t_h)).json()["items"]
    await client.post(f"/api/v1/lessons/{lib[0]['lesson_id']}/copy", headers=t_h)
    analysis = (await client.post("/api/v1/trainer/assistant", json={"message": "analiz et"}, headers=t_h)).json()
    assert analysis["lessons_seen"] == 1 and analysis["intent"] == "analyze" and "Bacak kuvveti" in analysis["coverage"]
    tips = (await client.post("/api/v1/trainer/assistant", json={"message": "ne ekleyebilirim"}, headers=t_h)).json()
    assert tips["suggestions"] and all({"area", "name", "dose"} <= set(s) for s in tips["suggestions"])
    plan = (await client.post("/api/v1/trainer/assistant", json={"message": "yeni ders planı yaz"}, headers=t_h)).json()
    assert plan["plan"]["branch"] == "yoga" and len(plan["plan"]["blocks"]) == 3  # approved_trainer teaches yoga first
    _, member = await make_user()
    assert (await client.post("/api/v1/trainer/assistant", json={"message": "x"}, headers=member)).status_code == 403


async def test_review_and_animations(client):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    item = (await client.get("/api/v1/lessons/library?branch=pilates", headers=t_h)).json()["items"][0]
    assert (
        await client.post(f"/api/v1/admin/lessons/{item['lesson_id']}/review", json={"approved": True}, headers=t_h)
    ).status_code == 403
    ok = (
        await client.post(f"/api/v1/admin/lessons/{item['lesson_id']}/review", json={"approved": True}, headers=admin)
    ).json()
    assert ok["status"] == "approved"
    try:
        # a restart re-syncs the library content but keeps the review status
        from src.database.db import SessionLocal
        from src.database.db_services import lessons as lessons_db
        from src.services.training.lesson_library import library

        async with SessionLocal() as db:
            await lessons_db.sync_library(db, library())
        assert (await client.get(f"/api/v1/lessons/{item['lesson_id']}", headers=t_h)).json()["status"] == "approved"
    finally:
        await client.post(f"/api/v1/admin/lessons/{item['lesson_id']}/review", json={"approved": False}, headers=admin)

    saved = await client.post(
        "/api/v1/trainer/animations", json={"move": "squat", "title": "Squat tekniği", "speed": "slow"}, headers=t_h
    )
    assert saved.status_code == 201 and saved.json()["speed"] == "slow"
    assert [a["move"] for a in (await client.get("/api/v1/trainer/animations", headers=t_h)).json()] == ["squat"]
    assert (
        await client.post(
            "/api/v1/trainer/animations", json={"move": "squat", "title": "x x", "speed": "turbo"}, headers=t_h
        )
    ).status_code == 422
    assert (
        await client.delete(f"/api/v1/trainer/animations/{saved.json()['animation_id']}", headers=t_h)
    ).status_code == 204
