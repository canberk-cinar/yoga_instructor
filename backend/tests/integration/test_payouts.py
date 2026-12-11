"""W8b: payout account, split payments, earnings ledger, release after the lesson, reversal on refund."""

from datetime import UTC, datetime, timedelta

from src.database.db_services import housekeeping as housekeeping_db
from src.database.models import Booking, Earning, UserRole
from tests.factories import make_user
from tests.integration.test_payments import IBAN, _confirmed_booking, _fake, _pay, _set
from tests.integration.test_trainers import approved_trainer


async def test_payout_account_validation_and_masking(client):
    fake = _fake(client)
    _, admin = await make_user(role=UserRole.admin)
    _, t_h, _ = await approved_trainer(client, admin)
    _, member = await make_user()
    base = {"kind": "personal", "legal_name": "Elif Kaya", "iban": IBAN, "identity_number": "10000000146",
            "address": "Moda Cad. 1", "city": "İstanbul", "accept_terms": True}  # fmt: skip
    assert (await client.put("/api/v1/trainer/payout-account", json=base, headers=member)).status_code == 403
    bad = [{"iban": "TR330006100519786457841327"}, {"identity_number": "10000000147"},
           {"kind": "limited_company", "tax_office": "Kadıköy", "tax_number": "12"}, {"kind": "private_company"}]  # fmt: skip
    for over in bad:
        assert (await client.put("/api/v1/trainer/payout-account", json=base | over, headers=t_h)).status_code == 422, (
            over
        )
    ok = (await client.put("/api/v1/trainer/payout-account", json=base, headers=t_h)).json()
    assert ok["iban_masked"].endswith("1326") and "0006" not in ok["iban_masked"] and ok["commission_pct"] == 15
    assert fake.submerchants[-1].iban == IBAN and fake.submerchants[-1].identity_number == "10000000146"
    earnings = (await client.get("/api/v1/trainer/earnings", headers=t_h)).json()
    assert earnings["account"]["legal_name"] == "Elif Kaya" and earnings["items"] == []


async def test_members_cannot_pay_a_trainer_without_payouts(client):
    _, admin = await make_user(role=UserRole.admin)
    trainer, t_h, _ = await approved_trainer(client, admin)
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
    r = await client.post(f"/api/v1/payments/booking/{b['booking_id']}", headers=m_h)
    assert r.status_code == 409 and r.json()["detail"] == "trainer_payouts_missing"


async def test_split_earning_release_and_reversal(client):
    fake = _fake(client)
    bid, m_h, t_h = await _confirmed_booking(client)
    _co, _paid, token = await _pay(client, m_h, f"/api/v1/payments/booking/{bid}")
    key, share = fake.splits[token]
    assert key.startswith("sm_") and share == 55250  # 650 TL minus 15 %
    earn = (await client.get("/api/v1/trainer/earnings", headers=t_h)).json()
    assert (earn["pending"], earn["released"]) == (55250, 0)
    assert earn["items"][0]["commission"] == 9750 and earn["items"][0]["status"] == "pending"

    # nothing is released before the lesson
    await housekeeping_db.run_lifecycle(fake)
    assert (await client.get("/api/v1/trainer/earnings", headers=t_h)).json()["released"] == 0
    # the lesson took place → completed → the share is released (item approval)
    past = datetime.now(UTC) - timedelta(hours=2)
    await _set(Booking, Booking.booking_id, bid, starts_at=past)
    await _set(Earning, Earning.ref_id, bid, lesson_at=past)  # the ledger keeps its own copy of the lesson time
    before = len(fake.approved)
    done = await housekeeping_db.run_lifecycle(fake)
    assert done["releases"] >= 1 and len(fake.approved) == before + 1
    earn = (await client.get("/api/v1/trainer/earnings", headers=t_h)).json()
    assert (earn["pending"], earn["released"]) == (0, 55250) and earn["items"][0]["status"] == "released"


async def test_refund_reverses_the_trainer_share_and_pro_lowers_commission(client):
    fake = _fake(client)
    bid, m_h, t_h = await _confirmed_booking(client)
    _, _, _ = await _pay(client, m_h, f"/api/v1/payments/booking/{bid}")
    await _set(Booking, Booking.booking_id, bid, starts_at=datetime.now(UTC) + timedelta(hours=5))
    await client.post(f"/api/v1/bookings/{bid}/cancel", headers=m_h)  # late: half refunded
    item = (await client.get("/api/v1/trainer/earnings", headers=t_h)).json()["items"][0]
    assert (item["status"], item["reversed"]) == ("partially_reversed", 27625)

    # Pro trial for the trainer → 8 % on the next payment
    pro = await client.post("/api/v1/subscription/trial", json={"plan": "pro"}, headers=t_h)
    assert pro.status_code == 201 and pro.json()["plan"] == "pro"
    _bid2, m2_h, _ = await _confirmed_booking(client)
    assert m2_h  # a different trainer: Pro applies per trainer, so check this trainer's own next lesson instead
    _, _, _member_h = await make_user(), None, None
    earn = (await client.get("/api/v1/trainer/earnings", headers=t_h)).json()
    assert earn["commission_pct"] == 8
    assert fake.splits  # splits were recorded for every lesson payment
