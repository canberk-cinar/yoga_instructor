"""W6b: OSM gym import, trainer gyms and availability, booking lifecycle, reviews."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import update

from scripts import import_osm_gyms
from src.database.db import SessionLocal
from src.database.db_services import booking as booking_db
from src.database.db_services import gyms as gyms_db
from src.database.db_services import housekeeping as housekeeping_db
from src.database.models import Booking, UserRole
from src.services.booking import TZ, slot_start
from src.services.osm import parse
from tests.factories import make_user
from tests.integration.test_trainers import approved_trainer

SAMPLE = Path(__file__).parents[1] / "fixtures" / "overpass_sample.json"


async def _import() -> None:
    async with SessionLocal() as db:
        await gyms_db.upsert_osm(db, parse(json.loads(SAMPLE.read_text()), default_city="İstanbul"))


def _next(weekday: int, minute: int, weeks: int = 1) -> datetime:
    """A slot at least a few days ahead on `weekday` (Istanbul)."""
    today = datetime.now(UTC).astimezone(TZ).date()
    day = today + timedelta(days=(weekday - today.weekday()) % 7 + 7 * (weeks - 1))
    if day <= today + timedelta(days=1):
        day += timedelta(days=7)
    return slot_start(day, minute)


async def _trainer(client, admin, *, gyms=True):
    trainer, headers, _ = await approved_trainer(client, admin)
    await client.patch("/api/v1/trainer/profile", json={"price_online": 650, "price_in_person": 800}, headers=headers)
    await client.put("/api/v1/trainer/availability", json={"slots": [{"weekday": 2, "minute": 18 * 60 + 30},
                                                                      {"weekday": 4, "minute": 9 * 60}]}, headers=headers)  # fmt: skip
    gym_ids = []
    if gyms:
        found = (await client.get("/api/v1/gyms?q=Demir", headers=headers)).json()
        gym_ids = [found[0]["gym_id"]]
        await client.put("/api/v1/trainer/gyms", json={"gym_ids": gym_ids}, headers=headers)
    return trainer, headers, gym_ids


async def test_osm_import_is_idempotent_and_searchable(client):
    assert import_osm_gyms.main(["--from-file", str(SAMPLE), "--city", "İstanbul", "--dry-run"]) == 0
    await _import()
    await _import()  # refresh by OSM id: no duplicates
    _, headers = await make_user()
    box = (await client.get("/api/v1/gyms?bbox=40.98,29.02,41.00,29.04", headers=headers)).json()
    names = [g["name"] for g in box]
    assert names.count("Demir Salon Moda") == 1 and "Nefes Yoga Stüdyo" in names and "Atölye Box" in names
    assert (await client.get("/api/v1/gyms?bbox=30,20,45,40", headers=headers)).status_code == 422  # too large
    assert (await client.get("/api/v1/gyms", headers=headers)).status_code == 422
    demir = next(g for g in box if g["name"] == "Demir Salon Moda")
    assert demir["address"] == "Moda Caddesi 41, Moda" and demir["tags"]["opening_hours"] == "Mo-Su 06:00-23:00"
    detail = (await client.get(f"/api/v1/gyms/{demir['gym_id']}", headers=headers)).json()
    assert "OpenStreetMap" in detail["attribution"]


async def test_booking_lifecycle_and_review(client):
    await _import()
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, gym_ids = await _trainer(client, admin)
    member, m_h = await make_user()
    tid = str(trainer.user_id)

    slots = (await client.get(f"/api/v1/trainers/{tid}/slots?days=14", headers=m_h)).json()
    assert slots["modes"] == {"online": 650, "in_person": 800} and slots["gyms"][0]["gym_id"] == gym_ids[0]
    assert slots["slots"] and all(not s["taken"] for s in slots["slots"])
    at = _next(4, 9 * 60)  # Friday 09:00 Istanbul

    def body(**over):
        return {"trainer_id": tid, "starts_at": at.isoformat(), "mode": "online", "accept_policy": True, **over}

    assert (
        await client.post(
            "/api/v1/bookings", json=body(starts_at=(at + timedelta(minutes=30)).isoformat()), headers=m_h
        )
    ).status_code == 422
    assert (
        await client.post("/api/v1/bookings", json=body(mode="in_person"), headers=m_h)
    ).status_code == 422  # no gym
    assert (await client.post("/api/v1/bookings", json=body(), headers=t_h)).status_code == 422  # self
    made = await client.post(
        "/api/v1/bookings", json=body(mode="in_person", gym_id=gym_ids[0], note="Diz hassas"), headers=m_h
    )
    assert made.status_code == 201, made.text
    b = made.json()
    assert (b["status"], b["price"], b["gym"]["name"], b["other_name"]) == (
        "requested",
        800,
        "Demir Salon Moda",
        "Elif Kaya",
    )
    _, other_m = await make_user()
    assert (await client.post("/api/v1/bookings", json=body(), headers=other_m)).status_code == 409  # slot held
    taken = (await client.get(f"/api/v1/trainers/{tid}/slots?days=14", headers=other_m)).json()["slots"]
    assert any(s["taken"] for s in taken)

    t_list = (await client.get("/api/v1/bookings?role=trainer", headers=t_h)).json()
    assert t_list[0]["note"] == "Diz hassas" and t_list[0]["role"] == "trainer"
    bid = b["booking_id"]
    assert (await client.post(f"/api/v1/bookings/{bid}/accept", headers=m_h)).status_code == 403
    assert (await client.post(f"/api/v1/bookings/{bid}/accept", headers=t_h)).json()["status"] == "confirmed"
    assert (await client.post(f"/api/v1/bookings/{bid}/decline", headers=t_h)).status_code == 409
    titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=m_h)).json()]
    assert "Randevun onaylandı" in titles
    assert (
        await client.post(f"/api/v1/bookings/{bid}/review", json={"rating": 5}, headers=m_h)
    ).status_code == 409  # not yet

    # the lesson takes place (moved into the past), housekeeping completes it, the member reviews once
    async with SessionLocal() as db:
        await db.execute(update(Booking).where(Booking.booking_id == b["booking_id"])
                         .values(starts_at=datetime.now(UTC) - timedelta(hours=2)))  # fmt: skip
        await db.commit()
    assert (await housekeeping_db.run_lifecycle())["bookings"] >= 1
    mine = (await client.get("/api/v1/bookings", headers=m_h)).json()[0]
    assert mine["status"] == "completed" and mine["can_review"]
    r = await client.post(
        f"/api/v1/bookings/{bid}/review", json={"rating": 5, "comment": "Çok faydalıydı"}, headers=m_h
    )
    assert r.status_code == 201
    assert (await client.post(f"/api/v1/bookings/{bid}/review", json={"rating": 4}, headers=m_h)).status_code == 409
    reviews = (await client.get(f"/api/v1/trainers/{tid}/reviews", headers=other_m)).json()
    assert (reviews["average"], reviews["count"], reviews["lessons"]) == (5.0, 1, 1)
    profile = (await client.get(f"/api/v1/trainers/{tid}", headers=other_m)).json()
    assert profile["rating_avg"] == 5.0 and profile["gyms"][0]["name"] == "Demir Salon Moda"
    export = (await client.get("/api/v1/me/export", headers=m_h)).json()
    assert export["bookings"][0]["status"] == "completed"
    assert member.user_id


async def test_cancellation_rules(client):
    await _import()
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await _trainer(client, admin, gyms=False)
    _, m_h = await make_user()
    at = _next(2, 18 * 60 + 30)
    made = (await client.post("/api/v1/bookings", json={"trainer_id": str(trainer.user_id), "starts_at": at.isoformat(),
                                                        "mode": "online", "accept_policy": True}, headers=m_h)).json()  # fmt: skip
    canceled = (await client.post(f"/api/v1/bookings/{made['booking_id']}/cancel", headers=m_h)).json()
    assert canceled["booking"]["status"] == "canceled" and canceled["late"] is False
    assert (await client.post(f"/api/v1/bookings/{made['booking_id']}/cancel", headers=m_h)).status_code == 409
    # the slot is free again
    again = await client.post("/api/v1/bookings", json={"trainer_id": str(trainer.user_id), "starts_at": at.isoformat(),
                                                         "mode": "online", "accept_policy": True}, headers=m_h)  # fmt: skip
    assert again.status_code == 201
    _, stranger = await make_user()
    assert (
        await client.post(f"/api/v1/bookings/{again.json()['booking_id']}/cancel", headers=stranger)
    ).status_code == 404
    by_trainer = (await client.post(f"/api/v1/bookings/{again.json()['booking_id']}/cancel", headers=t_h)).json()
    assert by_trainer["booking"]["canceled_by"] == "trainer"


async def test_availability_and_gym_validation(client):
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    bad = await client.put("/api/v1/trainer/availability", json={"slots": [{"weekday": 1, "minute": 7}]}, headers=t_h)
    assert bad.status_code == 422
    ok = await client.put(
        "/api/v1/trainer/availability", json={"slots": [{"weekday": 0, "minute": 600}] * 2}, headers=t_h
    )
    assert ok.json() == {"slots": [{"weekday": 0, "minute": 600}]}

    assert (
        await client.put("/api/v1/trainer/gyms", json={"gym_ids": [str(uuid.uuid4())]}, headers=t_h)
    ).status_code == 404
    _, member = await make_user()
    assert (await client.get("/api/v1/trainer/availability", headers=member)).status_code == 404


async def test_stale_requests_are_declined_by_housekeeping(client):
    await _import()
    _, admin = await make_user(role=UserRole.admin)
    trainer, _, _ = await _trainer(client, admin, gyms=False)
    _, m_h = await make_user()
    at = _next(4, 9 * 60)
    made = (await client.post("/api/v1/bookings", json={"trainer_id": str(trainer.user_id), "starts_at": at.isoformat(),
                                                        "mode": "online", "accept_policy": True}, headers=m_h)).json()  # fmt: skip
    async with SessionLocal() as db:
        await db.execute(update(Booking).where(Booking.booking_id == made["booking_id"])
                         .values(starts_at=datetime.now(UTC) - timedelta(minutes=5)))  # fmt: skip
        await db.commit()
        await booking_db.complete_ended(db)
    assert (await client.get("/api/v1/bookings", headers=m_h)).json()[0]["status"] == "declined"
