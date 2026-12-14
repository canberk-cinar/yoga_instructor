"""Plans, trials, store subscriptions and what the free plan locks."""

import uuid
from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from src.config import get_settings
from src.services.training.library import load_library
from tests.factories import make_user
from tests.integration.test_chat_api import make_agent


async def test_plans_are_public(client):
    body = (await client.get("/api/v1/plans")).json()
    assert body["plans"]["premium"]["price_month"] == 149 and body["trial_days"] == 7
    assert {r["label"] for r in body["comparison"]["member"]} >= {"Programı sohbetle düzenleme"}


async def test_trial_once_cancel_keeps_access(client):
    _, headers = await make_user()
    free = (await client.get("/api/v1/me", headers=headers)).json()["plan"]
    assert (free["plan"], free["status"], free["trial_available"], free["ai_daily"]) == (
        "free",
        "free",
        True,
        get_settings().llm_daily_request_limit,
    )

    trial = await client.post(
        "/api/v1/subscription/trial", json={"plan": "premium", "period": "month"}, headers=headers
    )
    assert trial.status_code == 201
    t = trial.json()
    assert (t["plan"], t["status"], t["ai_daily"], t["trial_available"]) == ("premium", "trialing", 100, False)
    assert set(t["features"]) == {"program_chat", "equipment_program"}
    assert (
        await client.post("/api/v1/subscription/trial", json={"plan": "premium"}, headers=headers)
    ).status_code == 409

    canceled = (await client.post("/api/v1/subscription/cancel", json={}, headers=headers)).json()
    assert canceled["status"] == "canceled" and canceled["plan"] == "premium"  # access until the trial ends
    assert (await client.post("/api/v1/subscription/trial", json={"plan": "pro"}, headers=headers)).status_code == 403


async def test_free_plan_locks_swaps_and_equipment(client):
    _, headers = await make_user()
    body = {"coach": "atlas", "days_per_week": 3, "place": "home", "equipment": {"dumbbell": None, "bench": None}}
    await client.patch("/api/v1/me/profile", json=body, headers=headers)
    program = (await client.post("/api/v1/program?start=2026-12-14", headers=headers)).json()
    lib = load_library()
    used = {i["exercise"] for s in program["sessions"] for i in s["items"]}
    assert used and all(not lib[e].needs for e in used)  # bodyweight only: the ticked dumbbell is not used
    s = program["sessions"][0]
    locked = await client.get(f"/api/v1/program/sessions/{s['session_id']}/alternatives?index=0", headers=headers)
    assert locked.status_code == 403 and locked.json()["detail"] == "feature_locked:program_chat"


async def test_chat_quota_follows_the_plan(client):
    app = client._transport.app
    app.state.agent = make_agent()
    try:
        _, headers = await make_user()
        assert (await client.get("/api/v1/me/quota", headers=headers)).json()[
            "limit"
        ] == get_settings().llm_daily_request_limit
        await client.post("/api/v1/subscription/trial", json={"plan": "premium"}, headers=headers)
        assert (await client.get("/api/v1/me/quota", headers=headers)).json()["limit"] == 100
    finally:
        app.state.agent = None


def store_event(user_id, *, type="INITIAL_PURCHASE", at=0, days=30, **over):
    now = datetime.now(UTC)
    ms = lambda when: int(when.timestamp() * 1000)  # noqa: E731
    return {
        "event": {
            "type": type,
            "app_user_id": str(user_id),
            "product_id": "forma_premium_month:base",
            "original_transaction_id": f"tx-{user_id}",
            "event_timestamp_ms": ms(now + timedelta(seconds=at)),
            "expiration_at_ms": ms(now + timedelta(days=days)),
            **over,
        }
    }


async def test_store_webhook_is_closed_without_a_secret(client):
    user, _ = await make_user()
    r = await client.post("/api/v1/billing/revenuecat", json=store_event(user.user_id))
    assert r.status_code == 503


async def test_store_subscription_follows_the_events(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "revenuecat_webhook_secret", SecretStr("hook-secret"))
    user, headers = await make_user()
    hook = {"Authorization": "hook-secret"}

    async def send(**event):
        return await client.post("/api/v1/billing/revenuecat", json=store_event(user.user_id, **event), headers=hook)

    async def plan():
        return (await client.get("/api/v1/subscription", headers=headers)).json()

    wrong = await client.post(
        "/api/v1/billing/revenuecat", json=store_event(user.user_id), headers={"Authorization": "guess"}
    )
    assert wrong.status_code == 401 and (await plan())["plan"] == "free"

    assert (await send()).json() == {"applied": True}
    p = await plan()
    assert (p["plan"], p["status"], p["store"], p["trial_available"]) == ("premium", "active", True, False)
    # The store would keep charging, so the app cannot "cancel" it.
    assert (await client.post("/api/v1/subscription/cancel", json={}, headers=headers)).status_code == 409

    assert (await send(type="CANCELLATION", at=10)).json() == {"applied": True}
    assert (await plan())["status"] == "canceled" and (await plan())["plan"] == "premium"
    # A late copy of the older purchase does not revive it.
    assert (await send()).json() == {"applied": False}
    assert (await plan())["status"] == "canceled"
    # A refund or expiry ends access.
    assert (await send(type="EXPIRATION", at=20, days=-1)).json() == {"applied": True}
    assert (await plan())["plan"] == "free"


async def test_store_events_that_cannot_apply_are_accepted_and_dropped(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "revenuecat_webhook_secret", SecretStr("hook-secret"))
    user, _ = await make_user()
    hook = {"Authorization": "hook-secret"}
    for body in (
        store_event(uuid.uuid4()),
        store_event("$RCAnonymousID:abc"),
        store_event(user.user_id, product_id="other_app"),
        store_event(user.user_id, type="TEST"),
    ):
        r = await client.post("/api/v1/billing/revenuecat", json=body, headers=hook)
        assert (r.status_code, r.json()) == (200, {"applied": False})
