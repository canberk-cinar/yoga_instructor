"""The bell: events write notifications, the owner reads and marks them, housekeeping sends trial notices."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from src.database.db import SessionLocal
from src.database.db_services import housekeeping as housekeeping_db
from src.database.db_services import notifications as notification_db
from src.database.models import Notification, Subscription
from tests.factories import make_user


async def test_events_notify_and_the_owner_marks_read(client):
    _, headers = await make_user()
    _, other = await make_user()
    await client.patch("/api/v1/me/profile", json={"coach": "atlas", "days_per_week": 3}, headers=headers)
    await client.post("/api/v1/program?start=2026-12-14", headers=headers)
    await client.post("/api/v1/subscription/trial", json={"plan": "premium"}, headers=headers)

    assert (await client.get("/api/v1/notifications/unread-count", headers=headers)).json() == {"unread": 2}
    items = (await client.get("/api/v1/notifications", headers=headers)).json()
    assert [n["type"] for n in items] == ["pay", "coach"]  # newest first
    assert items[1]["title"] == "Atlas programını yazdı" and items[1]["link"] == "/program"
    assert [n["type"] for n in (await client.get("/api/v1/notifications?type=coach", headers=headers)).json()] == [
        "coach"
    ]

    nid = items[0]["notification_id"]
    assert (await client.post(f"/api/v1/notifications/{nid}/read", headers=other)).status_code == 404  # not yours
    assert (await client.post(f"/api/v1/notifications/{nid}/read", headers=headers)).status_code == 204
    unread = (await client.get("/api/v1/notifications?unread=true", headers=headers)).json()
    assert [n["type"] for n in unread] == ["coach"]
    assert (await client.post("/api/v1/notifications/read-all", headers=headers)).json() == {"unread": 0}
    assert (await client.get("/api/v1/notifications/unread-count", headers=headers)).json() == {"unread": 0}
    assert (await client.get("/api/v1/notifications", headers=other)).json() == []


async def test_dedupe_key_writes_once(client):
    user, _ = await make_user()
    async with SessionLocal() as db:
        first = await notification_db.notify(db, user.user_id, type="system", title="a", body="b", dedupe_key="k1")
        second = await notification_db.notify(db, user.user_id, type="system", title="a", body="b", dedupe_key="k1")
        assert (first, second) == (True, False)
        assert await notification_db.unread_count(db, user.user_id) == 1


async def test_housekeeping_sends_one_trial_notice_and_drops_old_rows(client):
    user, headers = await make_user()
    await client.post("/api/v1/subscription/trial", json={"plan": "premium"}, headers=headers)
    async with SessionLocal() as db:
        await db.execute(
            update(Subscription)
            .where(Subscription.user_id == user.user_id)
            .values(access_until=datetime.now(UTC) + timedelta(days=1))
        )
        db.add(Notification(user_id=user.user_id, type="system", title="old", body="x",
                            created_at=datetime.now(UTC) - timedelta(days=120)))  # fmt: skip
        await db.commit()

    first = await housekeeping_db.run_once()
    again = await housekeeping_db.run_once()
    assert first["trial_notices"] >= 1 and again["trial_notices"] == 0 and first["notifications"] >= 1
    titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=headers)).json()]
    assert titles.count("Premium denemen yakında bitiyor") == 1 and "old" not in titles
