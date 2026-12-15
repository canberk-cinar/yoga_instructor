"""W4: measurements, photos (consent, privacy, erasure), weekly report and records."""

import io
from datetime import datetime, timedelta

from PIL import Image

from src.config import get_settings
from tests.factories import erase_archived, make_user


def _jpeg() -> bytes:
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"
    Image.new("RGB", (64, 48), (10, 120, 90)).save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


async def _consent(client, headers):
    for t in (await client.get("/api/v1/consent-texts")).json():
        await client.post(
            "/api/v1/me/consents",
            json={"scope": t["scope"], "text_version": t["version"], "text_sha256": t["sha256"]},
            headers=headers,
        )


def _files_of(user_id) -> list:
    root = get_settings().private_storage_dir / "photos" / str(user_id)
    return list(root.glob("*.jpg")) if root.exists() else []


async def test_measurements_need_consent_and_replace_per_day(client):
    _, headers = await make_user()
    body = {"kind": "weight", "value": 84.9, "measured_on": "2026-12-10"}
    assert (await client.post("/api/v1/progress/body", json=body, headers=headers)).status_code == 409
    await _consent(client, headers)
    assert (await client.post("/api/v1/progress/body", json=body, headers=headers)).status_code == 201
    second = await client.post("/api/v1/progress/body", json={**body, "value": 84.5}, headers=headers)
    await client.post(
        "/api/v1/progress/body", json={"kind": "waist", "value": 84, "measured_on": "2026-12-10"}, headers=headers
    )
    rows = (await client.get("/api/v1/progress/body", headers=headers)).json()
    assert sorted((r["kind"], r["value"]) for r in rows) == [("waist", 84.0), ("weight", 84.5)]
    assert (await client.post("/api/v1/progress/body", json={**body, "kind": "iq"}, headers=headers)).status_code == 422
    deleted = await client.delete(f"/api/v1/progress/body/{second.json()['metric_id']}", headers=headers)
    assert deleted.status_code == 204


async def test_photos_are_private_cleaned_and_erased(client):
    user, headers = await make_user()
    files = {"file": ("me.jpg", _jpeg(), "image/jpeg")}
    assert (
        await client.post("/api/v1/progress/photos", files=files, data={"taken_on": "2026-12-01"}, headers=headers)
    ).status_code == 409
    await _consent(client, headers)
    up = await client.post(
        "/api/v1/progress/photos", files=files, data={"taken_on": "2026-12-01", "pose": "side"}, headers=headers
    )
    assert up.status_code == 201, up.text
    photo = up.json()
    assert photo["pose"] == "side" and (photo["width"], photo["height"]) == (64, 48)

    served = await client.get(f"/api/v1/progress/photos/{photo['photo_id']}/file", headers=headers)
    assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
    assert b"PhoneMaker" not in served.content and "private" in served.headers["cache-control"]
    _, stranger = await make_user()
    assert (await client.get(f"/api/v1/progress/photos/{photo['photo_id']}/file", headers=stranger)).status_code == 404

    bad = await client.post(
        "/api/v1/progress/photos",
        files={"file": ("x.jpg", b"not an image", "image/jpeg")},
        data={"taken_on": "2026-12-01"},
        headers=headers,
    )
    assert bad.status_code == 422

    await client.post(
        "/api/v1/progress/body", json={"kind": "weight", "value": 80, "measured_on": "2026-12-01"}, headers=headers
    )
    assert len(_files_of(user.user_id)) == 1
    # Withdrawing the health consent erases photos (rows and files) and measurements.
    assert (await client.delete("/api/v1/me/consents/health_data", headers=headers)).status_code == 200
    assert _files_of(user.user_id) == []
    await _consent(client, headers)
    assert (await client.get("/api/v1/progress/photos", headers=headers)).json() == []
    assert (await client.get("/api/v1/progress/body", headers=headers)).json() == []


async def test_account_deletion_removes_photo_files(client):
    user, headers = await make_user()
    await _consent(client, headers)
    await client.post(
        "/api/v1/progress/photos",
        files={"file": ("me.jpg", _jpeg(), "image/jpeg")},
        data={"taken_on": "2026-12-01"},
        headers=headers,
    )
    assert len(_files_of(user.user_id)) == 1
    assert (await client.delete("/api/v1/me", headers=headers)).status_code == 200
    assert len(_files_of(user.user_id)) == 1  # kept during the archive window
    await erase_archived(client, user.user_id)
    assert _files_of(user.user_id) == []


async def test_photo_delete(client):
    user, headers = await make_user()
    await _consent(client, headers)
    photo = (
        await client.post(
            "/api/v1/progress/photos",
            files={"file": ("me.jpg", _jpeg(), "image/jpeg")},
            data={"taken_on": "2026-12-01"},
            headers=headers,
        )
    ).json()
    assert (await client.delete(f"/api/v1/progress/photos/{photo['photo_id']}", headers=headers)).status_code == 204
    assert _files_of(user.user_id) == []


async def test_weekly_report_and_records(client):
    _, headers = await make_user()
    now = datetime.now()
    for days, load in ((8, 20), (1, 24)):
        start = now - timedelta(days=days)
        body = {"started_at": start.isoformat() + "Z", "finished_at": (start + timedelta(minutes=45)).isoformat() + "Z",
                "sets": [{"exercise": "goblet_squat", "set_no": 1, "reps": 8, "load_kg": load}]}  # fmt: skip
        assert (await client.post("/api/v1/workouts", json=body, headers=headers)).status_code == 201
    report = (await client.get("/api/v1/progress/weeks?count=4", headers=headers)).json()
    assert len(report) == 4 and sum(w["done"] for w in report) == 2
    assert all(w["comment"] and w["goal"] for w in report)
    rec = (await client.get("/api/v1/progress/records", headers=headers)).json()
    assert rec[0]["exercise"] == "goblet_squat" and rec[0]["load_kg"] == 24 and rec[0]["previous_e1rm"] is not None
