"""W7: group classes (capacity, waitlist, minimum, cancel, attendance) and LiveKit room tokens."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import update

from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import housekeeping as housekeeping_db
from src.database.models import Booking, GroupClass, UserRole
from tests.factories import make_user
from tests.integration.test_trainers import approved_trainer

SECRET = "test-livekit-secret-0123456789abcdef"


@pytest.fixture
def livekit(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "livekit_url", "wss://livekit.test")
    monkeypatch.setattr(s, "livekit_api_key", "testkey")
    from pydantic import SecretStr

    monkeypatch.setattr(s, "livekit_api_secret", SecretStr(SECRET))
    return s


def _class(**over):
    at = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0)
    return {
        "title": "Pazar Yoga Akışı", "branch": "yoga:vinyasa", "level": "all", "description": "Mat getir.",
        "mode": "online", "starts_at": at.isoformat(), "minutes": 60, "capacity": 2, "min_participants": 2,
        "price": 250, **over,
    }  # fmt: skip


async def _move(class_id: str, starts_at: datetime) -> None:
    async with SessionLocal() as db:
        await db.execute(
            update(GroupClass).where(GroupClass.class_id == uuid.UUID(class_id)).values(starts_at=starts_at)
        )
        await db.commit()


async def test_capacity_waitlist_promotion_and_notifications(client):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await approved_trainer(client, admin)
    _, member = await make_user()
    assert (await client.post("/api/v1/trainer/classes", json=_class(), headers=member)).status_code == 403
    assert (await client.post("/api/v1/trainer/classes", json=_class(branch="nope"), headers=t_h)).status_code == 422
    soon = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    assert (await client.post("/api/v1/trainer/classes", json=_class(starts_at=soon), headers=t_h)).status_code == 422
    assert (
        await client.post("/api/v1/trainer/classes", json=_class(min_participants=3), headers=t_h)
    ).status_code == 422
    assert (await client.post("/api/v1/trainer/classes", json=_class(mode="in_person"), headers=t_h)).status_code == 422
    made = await client.post("/api/v1/trainer/classes", json=_class(), headers=t_h)
    assert made.status_code == 201, made.text
    cid = made.json()["class_id"]

    _a, a_h = await make_user()
    b, b_h = await make_user()
    c, c_h = await make_user()
    assert (await client.post(f"/api/v1/classes/{cid}/enroll", headers=a_h)).json()["status"] == "enrolled"
    assert (await client.post(f"/api/v1/classes/{cid}/enroll", headers=a_h)).json()[
        "status"
    ] == "enrolled"  # idempotent
    assert (await client.post(f"/api/v1/classes/{cid}/enroll", headers=b_h)).json()["status"] == "enrolled"
    third = (await client.post(f"/api/v1/classes/{cid}/enroll", headers=c_h)).json()
    assert third["status"] == "waitlisted" and third["class"]["enrolled"] == 2 and third["class"]["waitlisted"] == 1
    assert (await client.post(f"/api/v1/classes/{cid}/enroll", headers=t_h)).status_code == 422  # own class

    listed = (await client.get("/api/v1/classes?branch=yoga", headers=c_h)).json()
    mine = next(x for x in listed if x["class_id"] == cid)
    assert mine["my_status"] == "waitlisted" and mine["trainer_name"] == "Elif Kaya"
    assert cid not in [x["class_id"] for x in (await client.get("/api/v1/classes?branch=pilates", headers=c_h)).json()]

    # A leaves → C is promoted and told
    await client.post(f"/api/v1/classes/{cid}/leave", headers=a_h)
    assert [x["my_status"] for x in (await client.get("/api/v1/classes/mine", headers=c_h)).json()] == ["enrolled"]
    titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=c_h)).json()]
    assert "Pazar Yoga Akışı dersinde yer açıldı" in titles
    assert (await client.post(f"/api/v1/classes/{cid}/leave", headers=a_h)).status_code == 404

    detail = (await client.get(f"/api/v1/classes/{cid}", headers=t_h)).json()
    assert sorted(p["status"] for p in detail["participants"]) == ["enrolled", "enrolled"]
    assert (await client.get(f"/api/v1/classes/{cid}", headers=b_h)).json()["participants"] is None

    await client.post(f"/api/v1/trainer/classes/{cid}/remind", headers=t_h)
    await client.post(f"/api/v1/trainer/classes/{cid}/remind", headers=t_h)  # second press ignored
    reminders = [n for n in (await client.get("/api/v1/notifications", headers=b_h)).json() if n["type"] == "remind"]
    assert len(reminders) == 1
    _, stranger_t, _ = await approved_trainer(client, admin)
    assert (await client.post(f"/api/v1/trainer/classes/{cid}/remind", headers=stranger_t)).status_code == 404

    canceled = await client.post(f"/api/v1/trainer/classes/{cid}/cancel", json={"reason": "Hastalandım"}, headers=t_h)
    assert canceled.json()["status"] == "canceled"
    assert any(
        n["title"].startswith("Ders iptal edildi")
        for n in (await client.get("/api/v1/notifications", headers=b_h)).json()
    )
    assert (await client.post(f"/api/v1/classes/{cid}/enroll", headers=a_h)).status_code == 409
    assert trainer and b and c


async def test_housekeeping_cancels_under_minimum_and_attendance(client):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    low = (await client.post("/api/v1/trainer/classes", json=_class(min_participants=2, price=0), headers=t_h)).json()[
        "class_id"
    ]
    full = (await client.post("/api/v1/trainer/classes", json=_class(min_participants=1, price=0), headers=t_h)).json()[
        "class_id"
    ]
    a, a_h = await make_user()
    await client.post(f"/api/v1/classes/{low}/enroll", headers=a_h)
    await client.post(f"/api/v1/classes/{full}/enroll", headers=a_h)
    soon = datetime.now(UTC) + timedelta(hours=1)
    await _move(low, soon)
    await _move(full, soon)
    await housekeeping_db.run_lifecycle()
    states = {x["class_id"]: x["status"] for x in (await client.get("/api/v1/trainer/classes", headers=t_h)).json()}
    assert states[low] == "canceled" and states[full] == "scheduled"
    assert any(
        "Yeterli katılımcı olmadığı için" in n["body"]
        for n in (await client.get("/api/v1/notifications", headers=a_h)).json()
    )

    assert (
        await client.put(f"/api/v1/trainer/classes/{full}/attendance", json={"present": []}, headers=t_h)
    ).status_code == 409
    await _move(full, datetime.now(UTC) - timedelta(minutes=10))
    marked = (
        await client.put(f"/api/v1/trainer/classes/{full}/attendance", json={"present": [str(a.user_id)]}, headers=t_h)
    ).json()
    assert marked["participants"][0]["attended"] is True
    await _move(full, datetime.now(UTC) - timedelta(hours=3))
    await housekeeping_db.run_lifecycle()
    assert {x["class_id"]: x["status"] for x in (await client.get("/api/v1/trainer/classes", headers=t_h)).json()}[
        full
    ] == "done"


async def test_room_tokens(client, livekit):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await approved_trainer(client, admin)
    cid = (
        await client.post("/api/v1/trainer/classes", json=_class(capacity=3, min_participants=1), headers=t_h)
    ).json()["class_id"]
    a, a_h = await make_user()
    _, out_h = await make_user()
    await client.post(f"/api/v1/classes/{cid}/enroll", headers=a_h)
    assert (await client.post(f"/api/v1/rooms/class/{cid}/token", headers=a_h)).status_code == 409  # too early
    await _move(cid, datetime.now(UTC) + timedelta(minutes=5))
    assert (await client.post(f"/api/v1/rooms/class/{cid}/token", headers=out_h)).status_code == 403  # not enrolled

    member_tok = (await client.post(f"/api/v1/rooms/class/{cid}/token", headers=a_h)).json()
    claims = jwt.decode(member_tok["token"], SECRET, algorithms=["HS256"])
    assert claims["iss"] == "testkey" and claims["sub"] == str(a.user_id)
    assert claims["video"] == {"room": f"class-{cid}", "roomJoin": True, "canPublish": True, "canSubscribe": True,
                               "canPublishData": True, "roomAdmin": False}  # fmt: skip
    assert claims["exp"] - claims["nbf"] <= 15 * 60 and member_tok["url"] == "wss://livekit.test"
    assert member_tok["other_name"] == "Elif Kaya"
    trainer_tok = (await client.post(f"/api/v1/rooms/class/{cid}/token", headers=t_h)).json()
    assert jwt.decode(trainer_tok["token"], SECRET, algorithms=["HS256"])["video"]["roomAdmin"] is True
    room = next(x for x in (await client.get("/api/v1/classes/mine", headers=a_h)).json() if x["class_id"] == cid)
    assert room["room_open"] is True

    await _move(cid, datetime.now(UTC) - timedelta(hours=3))
    assert (await client.post(f"/api/v1/rooms/class/{cid}/token", headers=a_h)).status_code == 409  # ended
    assert trainer


async def test_booking_room_and_not_configured(client, livekit):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await approved_trainer(client, admin)
    await client.patch("/api/v1/trainer/profile", json={"price_online": 500}, headers=t_h)
    await client.put(
        "/api/v1/trainer/availability", json={"slots": [{"weekday": w, "minute": 600} for w in range(7)]}, headers=t_h
    )
    _, m_h = await make_user()
    slots = (await client.get(f"/api/v1/trainers/{trainer.user_id}/slots?days=7", headers=m_h)).json()["slots"]
    b = (await client.post("/api/v1/bookings", json={"trainer_id": str(trainer.user_id), "starts_at": slots[0]["starts_at"],
                                                     "mode": "online", "note": "Diz", "accept_policy": True}, headers=m_h)).json()  # fmt: skip
    bid = b["booking_id"]
    async with SessionLocal() as db:
        await db.execute(
            update(Booking)
            .where(Booking.booking_id == uuid.UUID(bid))
            .values(starts_at=datetime.now(UTC) + timedelta(minutes=5))
        )
        await db.commit()
    assert (
        await client.post(f"/api/v1/rooms/booking/{bid}/token", headers=m_h)
    ).status_code == 403  # not confirmed yet
    await client.post(f"/api/v1/bookings/{bid}/accept", headers=t_h)
    tok = (await client.post(f"/api/v1/rooms/booking/{bid}/token", headers=m_h)).json()
    assert tok["room"] == f"booking-{bid}" and tok["note"] == "Diz" and tok["other_name"] == "Elif Kaya"
    _, stranger = await make_user()
    assert (await client.post(f"/api/v1/rooms/booking/{bid}/token", headers=stranger)).status_code == 404
    livekit.livekit_url = ""
    assert (await client.post(f"/api/v1/rooms/booking/{bid}/token", headers=m_h)).status_code == 503


async def test_a_trainer_who_deletes_the_account_cancels_what_is_ahead(client):
    from tests.integration.test_gyms_bookings import _next, _trainer

    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await _trainer(client, admin, gyms=False)
    _, m_h = await make_user()
    at = _next(2, 18 * 60 + 30)
    booking = (
        await client.post(
            "/api/v1/bookings",
            json={
                "trainer_id": str(trainer.user_id),
                "starts_at": at.isoformat(),
                "mode": "online",
                "accept_policy": True,
            },
            headers=m_h,
        )
    ).json()
    cid = (await client.post("/api/v1/trainer/classes", json=_class(), headers=t_h)).json()["class_id"]
    await client.post(f"/api/v1/classes/{cid}/enroll", headers=m_h)

    assert (await client.delete("/api/v1/me", headers=t_h)).status_code == 200

    mine = (await client.get("/api/v1/bookings", headers=m_h)).json()
    assert [b["status"] for b in mine if b["booking_id"] == booking["booking_id"]] == ["canceled"]
    titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=m_h)).json()]
    assert "Randevu iptal edildi" in titles and any(t.startswith("Ders iptal edildi") for t in titles)
    async with SessionLocal() as db:
        cls = await db.get(GroupClass, uuid.UUID(cid))
    assert cls.status == "canceled"
