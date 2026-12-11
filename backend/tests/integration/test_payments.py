"""W8a: checkout → provider answer → grant, idempotency, refunds by the cancellation rules, deadlines."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from src.database.db import SessionLocal
from src.database.db_services import housekeeping as housekeeping_db
from src.database.models import Booking, GroupClass, UserRole
from tests.factories import make_user
from tests.integration.test_trainers import approved_trainer


def _fake(client):
    return client._transport.app.state.payments


async def _pay(client, headers, start_path: str, success=True, body=None):
    co = await client.post(start_path, json=body, headers=headers)
    assert co.status_code == 200, co.text
    token = co.json()["page_url"].rsplit("/", 1)[1]
    done = await client.post(f"/api/v1/payments/fake/{token}/complete", json={"success": success}, headers=headers)
    assert done.status_code == 200, done.text
    return co.json(), done.json(), token


IBAN = "TR330006100519786457841326"  # the standard example IBAN (valid checksum)


async def setup_payouts(client, t_h) -> None:
    body = {"kind": "personal", "legal_name": "Elif Kaya", "iban": IBAN, "identity_number": "10000000146",
            "address": "Moda Cad. 1", "city": "İstanbul", "accept_terms": True}  # fmt: skip
    r = await client.put("/api/v1/trainer/payout-account", json=body, headers=t_h)
    assert r.status_code == 200, r.text


async def _set(model, key, id_, **values):
    async with SessionLocal() as db:
        await db.execute(update(model).where(key == uuid.UUID(str(id_))).values(**values))
        await db.commit()


async def _confirmed_booking(client):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await approved_trainer(client, admin)
    await setup_payouts(client, t_h)
    await client.patch("/api/v1/trainer/profile", json={"price_online": 650}, headers=t_h)
    await client.put(
        "/api/v1/trainer/availability", json={"slots": [{"weekday": w, "minute": 600} for w in range(7)]}, headers=t_h
    )
    _, m_h = await make_user()
    slots = (await client.get(f"/api/v1/trainers/{trainer.user_id}/slots?days=14", headers=m_h)).json()["slots"]
    far = next(s for s in slots if datetime.fromisoformat(s["starts_at"]) > datetime.now(UTC) + timedelta(days=3))
    b = (await client.post("/api/v1/bookings", json={"trainer_id": str(trainer.user_id), "starts_at": far["starts_at"],
                                                     "mode": "online", "accept_policy": True}, headers=m_h)).json()  # fmt: skip
    await client.post(f"/api/v1/bookings/{b['booking_id']}/accept", headers=t_h)
    return b["booking_id"], m_h, t_h


async def test_premium_purchase_failure_then_success_and_idempotency(client):
    _, headers = await make_user()
    _, failed, _ = await _pay(client, headers, "/api/v1/payments/premium", success=False, body={"period": "month"})
    assert failed["status"] == "failed" and failed["failure"]
    assert (await client.get("/api/v1/me", headers=headers)).json()["plan"]["plan"] == "free"
    # start the purchase through the JSON body
    co = (await client.post("/api/v1/payments/premium", json={"period": "year"}, headers=headers)).json()
    assert co["amount"] == 119900
    token = co["page_url"].rsplit("/", 1)[1]
    paid = (
        await client.post(f"/api/v1/payments/fake/{token}/complete", json={"success": True}, headers=headers)
    ).json()
    assert paid["status"] == "paid" and paid["return_to"] == "/premium"
    plan = (await client.get("/api/v1/me", headers=headers)).json()["plan"]
    assert (plan["plan"], plan["status"]) == ("premium", "active")
    # the provider calling back again (or the browser) does not grant a second year
    again = await client.post("/api/v1/payments/callback", data={"token": token}, follow_redirects=False)
    assert again.status_code == 303 and again.headers["location"].endswith(f"/pay/result/{paid['order_id']}")
    async with SessionLocal() as db:
        from sqlalchemy import func, select

        from src.database.models import Subscription

        n = await db.scalar(select(func.count()).select_from(Subscription).where(Subscription.status == "active",
                                                                                   Subscription.user_id == uuid.UUID((await client.get("/api/v1/me", headers=headers)).json()["user"]["user_id"])))  # fmt: skip
    assert n == 1
    _, other = await make_user()
    assert (await client.get(f"/api/v1/payments/orders/{paid['order_id']}", headers=other)).status_code == 404
    assert (
        await client.post(f"/api/v1/payments/fake/{token}/complete", json={"success": True}, headers=other)
    ).status_code == 404
    unknown = await client.post("/api/v1/payments/callback", data={"token": "nope"}, follow_redirects=False)
    assert unknown.headers["location"].endswith("/pay/result/unknown")


async def test_booking_payment_and_refunds(client):
    fake = _fake(client)
    bid, m_h, t_h = await _confirmed_booking(client)
    assert (await client.post(f"/api/v1/payments/booking/{bid}", headers=t_h)).status_code == 403
    co, paid, _ = await _pay(client, m_h, f"/api/v1/payments/booking/{bid}")
    assert co["amount"] == 65000 and paid["status"] == "paid"
    assert (await client.get("/api/v1/bookings", headers=m_h)).json()[0]["paid"] is True
    assert (await client.post(f"/api/v1/payments/booking/{bid}", headers=m_h)).status_code == 409  # already paid

    # member cancels > 24 h ahead: full refund
    before = len(fake.refunds)
    out = (await client.post(f"/api/v1/bookings/{bid}/cancel", headers=m_h)).json()
    assert out["refunded"] == 65000 and fake.refunds[before:] == [(fake.refunds[-1][0], 65000)]
    order = (await client.get(f"/api/v1/payments/orders/{paid['order_id']}", headers=m_h)).json()
    assert order["status"] == "refunded" and order["refunds"][0]["status"] == "done"


async def test_late_member_cancel_refunds_half_and_trainer_cancel_refunds_all(client):
    bid, m_h, _ = await _confirmed_booking(client)
    await _pay(client, m_h, f"/api/v1/payments/booking/{bid}")
    await _set(Booking, Booking.booking_id, bid, starts_at=datetime.now(UTC) + timedelta(hours=5))
    out = (await client.post(f"/api/v1/bookings/{bid}/cancel", headers=m_h)).json()
    assert out["late"] is True and out["refunded"] == 32500

    bid2, m2_h, t2_h = await _confirmed_booking(client)
    await _pay(client, m2_h, f"/api/v1/payments/booking/{bid2}")
    await _set(Booking, Booking.booking_id, bid2, starts_at=datetime.now(UTC) + timedelta(hours=3))
    assert (await client.post(f"/api/v1/bookings/{bid2}/cancel", headers=t2_h)).json()["refunded"] == 65000


async def test_unpaid_lesson_canceled_at_deadline_and_paying_too_late(client):
    bid, m_h, _ = await _confirmed_booking(client)
    await _set(Booking, Booking.booking_id, bid, starts_at=datetime.now(UTC) + timedelta(minutes=90))
    assert (await client.post(f"/api/v1/payments/booking/{bid}", headers=m_h)).status_code == 409
    await housekeeping_db.run_lifecycle()
    b = (await client.get("/api/v1/bookings", headers=m_h)).json()[0]
    assert (b["status"], b["paid"]) == ("canceled", False)
    titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=m_h)).json()]
    assert "Ödenmeyen ders iptal edildi" in titles


async def test_refund_failures_are_retried_by_the_lifecycle_job(client):
    fake = _fake(client)
    bid, m_h, _ = await _confirmed_booking(client)
    _, paid, _ = await _pay(client, m_h, f"/api/v1/payments/booking/{bid}")
    fake.fail_refunds = True
    try:
        await client.post(f"/api/v1/bookings/{bid}/cancel", headers=m_h)
        order = (await client.get(f"/api/v1/payments/orders/{paid['order_id']}", headers=m_h)).json()
        assert order["status"] == "paid" and order["refunds"][0]["status"] == "pending"
    finally:
        fake.fail_refunds = False
    assert (await housekeeping_db.run_lifecycle(fake))["refunds"] >= 1
    order = (await client.get(f"/api/v1/payments/orders/{paid['order_id']}", headers=m_h)).json()
    assert order["status"] == "refunded" and order["refunds"][0]["status"] == "done"


async def test_class_seats_payment_release_and_minimum_refund(client):
    fake = _fake(client)
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    await setup_payouts(client, t_h)
    at = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0).isoformat()
    body = {"title": "Akış", "branch": "yoga", "mode": "online", "starts_at": at, "minutes": 60, "capacity": 5,
            "min_participants": 2, "price": 250}  # fmt: skip
    cid = (await client.post("/api/v1/trainer/classes", json=body, headers=t_h)).json()["class_id"]
    _, a_h = await make_user()
    _, b_h = await make_user()
    await client.post(f"/api/v1/classes/{cid}/enroll", headers=a_h)
    await client.post(f"/api/v1/classes/{cid}/enroll", headers=b_h)
    _, out_h = await make_user()
    assert (await client.post(f"/api/v1/payments/class/{cid}", headers=out_h)).status_code == 403
    await _pay(client, a_h, f"/api/v1/payments/class/{cid}")
    mine = (await client.get("/api/v1/classes/mine", headers=a_h)).json()[0]
    assert mine["my_paid"] is True

    # two hours before: B (unpaid) is released, the class falls below its minimum, A is refunded in full
    await _set(GroupClass, GroupClass.class_id, cid, starts_at=datetime.now(UTC) + timedelta(minutes=100))
    before = len(fake.refunds)
    await housekeeping_db.run_lifecycle(fake)
    assert [
        x["status"] for x in (await client.get("/api/v1/trainer/classes", headers=t_h)).json() if x["class_id"] == cid
    ] == ["canceled"]
    assert fake.refunds[before:][0][1] == 25000
    b_titles = [n["title"] for n in (await client.get("/api/v1/notifications", headers=b_h)).json()]
    assert "Yerin bırakıldı · Akış" in b_titles


async def test_class_leave_and_trainer_cancel_refund(client):
    fake = _fake(client)
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    await setup_payouts(client, t_h)
    at = (datetime.now(UTC) + timedelta(days=3)).replace(microsecond=0).isoformat()
    body = {"title": "Kuvvet", "branch": "kuvvet", "mode": "online", "starts_at": at, "minutes": 60, "capacity": 5,
            "min_participants": 1, "price": 300}  # fmt: skip
    cid = (await client.post("/api/v1/trainer/classes", json=body, headers=t_h)).json()["class_id"]
    _, a_h = await make_user()
    _, b_h = await make_user()
    for h in (a_h, b_h):
        await client.post(f"/api/v1/classes/{cid}/enroll", headers=h)
        await _pay(client, h, f"/api/v1/payments/class/{cid}")
    before = len(fake.refunds)
    await client.post(f"/api/v1/classes/{cid}/leave", headers=a_h)  # > 24 h: full
    assert fake.refunds[before:][0][1] == 30000
    await client.post(f"/api/v1/trainer/classes/{cid}/cancel", json={"reason": "Hastalandım"}, headers=t_h)
    assert [r[1] for r in fake.refunds[before + 1 :]] == [30000]  # only B is still paid
    history = (await client.get("/api/v1/payments/orders", headers=b_h)).json()
    assert history[0]["status"] == "refunded"
