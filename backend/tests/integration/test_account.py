"""W1 account flows: e-mail verification, password reset, cookie transport, profile, health-data
consent on the profile, sessions, password change, export, catalog."""

import re
import uuid

import pytest

from src.config import get_settings
from tests.factories import PASSWORD

NEW_PASSWORD = "another long passphrase"


@pytest.fixture
def outbox(client):
    mailer = client._transport.app.state.mailer
    mailer.outbox.clear()
    return mailer.outbox


def _email() -> str:
    return f"{uuid.uuid4().hex[:10]}@example.com"


async def _register(client, email=None, **extra):
    body = {"email": email or _email(), "password": PASSWORD, "accept_terms": True, **extra}
    r = await client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201, r.text
    return r


def _bearer(r) -> dict[str, str]:
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _code(outbox) -> str:
    match = re.search(r"\b(\d{6})\b", outbox[-1].body)
    assert match, outbox[-1].body
    return match.group(1)


async def _grant_health(client, headers):
    for t in (await client.get("/api/v1/consent-texts")).json():
        r = await client.post(
            "/api/v1/me/consents",
            json={"scope": t["scope"], "text_version": t["version"], "text_sha256": t["sha256"]},
            headers=headers,
        )
        assert r.status_code == 201


async def test_registration_sends_a_code_and_verification_works(client, outbox):
    r = await _register(client, display_name="  Deniz   Yılmaz ", signup_intent="trainer", marketing_opt_in=True)
    headers = _bearer(r)
    me = (await client.get("/api/v1/me", headers=headers)).json()
    assert me["user"]["email_verified"] is False and me["user"]["display_name"] == "Deniz Yılmaz"
    assert me["profile"]["signup_intent"] == "trainer" and me["profile"]["marketing_opt_in"] is True
    assert len(outbox) == 1
    code = _code(outbox)

    wrong = "000000" if code != "000000" else "111111"
    bad = await client.post("/api/v1/auth/verify-email", json={"code": wrong}, headers=headers)
    assert bad.status_code == 422 and "Attempts left: 4" in bad.json()["detail"]
    ok = await client.post("/api/v1/auth/verify-email", json={"code": code}, headers=headers)
    assert ok.status_code == 200 and ok.json()["email_verified"] is True
    # the code is single-use; verifying again is a no-op for a verified account
    again = await client.post("/api/v1/auth/verify-email", json={"code": code}, headers=headers)
    assert again.status_code == 200


async def test_verification_code_locks_after_five_wrong_tries(client, outbox):
    headers = _bearer(await _register(client))
    code = _code(outbox)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        await client.post("/api/v1/auth/verify-email", json={"code": wrong}, headers=headers)
    locked = await client.post("/api/v1/auth/verify-email", json={"code": code}, headers=headers)
    assert locked.status_code == 422  # the right code no longer helps: ask for a new one


async def test_resend_is_limited_to_one_per_minute(client, outbox):
    headers = _bearer(await _register(client))
    r = await client.post("/api/v1/auth/verify-email/resend", headers=headers)
    assert r.status_code == 429 and len(outbox) == 1


async def test_forgot_password_never_reveals_accounts_and_reset_signs_everyone_out(client, outbox):
    email = _email()
    first = await _register(client, email)
    outbox.clear()
    unknown = await client.post("/api/v1/auth/password/forgot", json={"email": _email()})
    assert unknown.status_code == 202 and outbox == []
    known = await client.post("/api/v1/auth/password/forgot", json={"email": email.upper()})
    assert known.status_code == 202 and len(outbox) == 1
    token = re.search(r"token=([\w%-]+)", outbox[-1].body).group(1)  # type: ignore[union-attr]

    short = await client.post("/api/v1/auth/password/reset", json={"token": token, "password": "short"})
    assert short.status_code == 422
    done = await client.post("/api/v1/auth/password/reset", json={"token": token, "password": NEW_PASSWORD})
    assert done.status_code == 204
    reused = await client.post("/api/v1/auth/password/reset", json={"token": token, "password": NEW_PASSWORD})
    assert reused.status_code == 422

    old_refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": first.json()["refresh_token"]})
    assert old_refresh.status_code == 401
    assert (await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})).status_code == 401
    assert (await client.post("/api/v1/auth/login", json={"email": email, "password": NEW_PASSWORD})).status_code == 200


async def test_cookie_transport_keeps_the_refresh_token_out_of_the_body(client, monkeypatch):
    # The test client talks plain http to a non-localhost host, where a Secure cookie is never sent back.
    monkeypatch.setattr(get_settings(), "refresh_cookie_secure", False)
    cookie = {"X-Auth-Transport": "cookie"}
    email = _email()
    r = await client.post(
        "/api/v1/auth/register", json={"email": email, "password": PASSWORD, "accept_terms": True}, headers=cookie
    )
    assert r.status_code == 201 and r.json()["refresh_token"] is None
    set_cookie = r.headers["set-cookie"]
    assert "forma_refresh=" in set_cookie and "HttpOnly" in set_cookie and "SameSite=strict" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    token = client.cookies.get("forma_refresh")
    assert token

    # the cookie only counts when the client asks for cookie transport
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401
    rotated = await client.post("/api/v1/auth/refresh", headers=cookie)
    assert rotated.status_code == 200 and rotated.json()["refresh_token"] is None
    assert client.cookies.get("forma_refresh") != token

    out = await client.post("/api/v1/auth/logout", headers=cookie)
    assert out.status_code == 204 and 'forma_refresh=""' in out.headers["set-cookie"]
    client.cookies.clear()


async def test_profile_updates_are_validated_against_the_catalog(client):
    headers = _bearer(await _register(client))
    ok = await client.patch(
        "/api/v1/me/profile",
        json={
            "goals": ["muscle", "fat", "muscle"],
            "level": "new",
            "days_per_week": 3,
            "session_minutes": 45,
            "sports": ["kuvvet", "yoga"],
            "place": "home",
            "equipment": {"dumbbell": "Orta 6–15 kg", "mat": None},
            "coach": "lina",
            "theme": "dark",
            "notifications": {"promo|mail": True, "pay|push": False},
        },
        headers=headers,
    )
    assert ok.status_code == 200, ok.text
    p = ok.json()["profile"]
    assert p["goals"] == ["muscle", "fat"] and p["equipment"]["dumbbell"] == "Orta 6–15 kg"
    assert p["notifications"]["promo|mail"] is True and p["notifications"]["pay|push"] is True  # locked on

    for bad in (
        {"goals": ["muscle", "fat", "cardio"]},
        {"level": "pro"},
        {"sports": ["golf"]},
        {"equipment": {"dumbbell": "500 kg"}},
        {"coach": "zeus"},
        {"days_per_week": 9},
        {"notifications": {"spam|push": True}},
        {},
    ):
        r = await client.patch("/api/v1/me/profile", json=bad, headers=headers)
        assert r.status_code == 422, bad

    done = await client.post("/api/v1/me/profile/complete", headers=headers)
    assert done.json()["profile"]["onboarding_completed_at"] is not None


async def test_pain_areas_need_the_health_consent_and_go_when_it_is_withdrawn(client):
    headers = _bearer(await _register(client))
    blocked = await client.patch("/api/v1/me/profile", json={"pain_areas": ["knee"]}, headers=headers)
    assert blocked.status_code == 409
    await _grant_health(client, headers)
    saved = await client.patch("/api/v1/me/profile", json={"pain_areas": ["knee", "back"]}, headers=headers)
    assert saved.status_code == 200 and saved.json()["profile"]["pain_areas"] == ["knee", "back"]
    assert saved.json()["health_processing_allowed"] is True

    app = client._transport.app
    from src.agents.graph import ChatAgent
    from src.agents.shared.fake_llm import FakeLLMProvider
    from src.agents.shared.runtime import AgentContext
    from src.composition import agent_ports

    app.state.agent = ChatAgent(AgentContext(**agent_ports(None), llm=FakeLLMProvider()))
    try:
        assert (await client.delete("/api/v1/me/consents/health_data", headers=headers)).status_code == 200
    finally:
        app.state.agent = None
    me = (await client.get("/api/v1/me", headers=headers)).json()
    assert me["profile"]["pain_areas"] == [] and me["health_processing_allowed"] is False
    history = (await client.get("/api/v1/me/consents/history", headers=headers)).json()
    assert any(h["scope"] == "health_data" and h["withdrawn_at"] for h in history)


async def test_sessions_list_marks_the_current_one_and_password_change_keeps_it(client):
    email = _email()
    a = await _register(client, email)
    b = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers={"User-Agent": "Phone app"}
    )
    sessions = (await client.get("/api/v1/me/sessions", headers=_bearer(a))).json()
    assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
    assert any(s["device"] == "Phone app" for s in sessions)

    wrong = await client.post(
        "/api/v1/me/password", json={"current_password": "nope", "new_password": NEW_PASSWORD}, headers=_bearer(a)
    )
    assert wrong.status_code == 401
    changed = await client.post(
        "/api/v1/me/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}, headers=_bearer(a)
    )
    assert changed.status_code == 204
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": a.json()["refresh_token"]})
    ).status_code == 200
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": b.json()["refresh_token"]})
    ).status_code == 401


async def test_ending_a_session(client):
    email = _email()
    a = await _register(client, email)
    b = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    sessions = (await client.get("/api/v1/me/sessions", headers=_bearer(a))).json()
    other = next(s for s in sessions if not s["current"])
    assert (await client.delete(f"/api/v1/me/sessions/{other['session_id']}", headers=_bearer(a))).status_code == 204
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": b.json()["refresh_token"]})
    ).status_code == 401
    assert (await client.delete(f"/api/v1/me/sessions/{uuid.uuid4()}", headers=_bearer(a))).status_code == 404


async def test_export_contains_account_profile_and_consents(client):
    headers = _bearer(await _register(client))
    await _grant_health(client, headers)
    data = (await client.get("/api/v1/me/export", headers=headers)).json()
    assert set(data) == {
        "user",
        "profile",
        "consents",
        "sessions",
        "messages",
        "trainer_profile",
        "bookings",
        "push_devices",
    }
    assert {c["scope"] for c in data["consents"]} == {"health_data", "cross_border_llm"}


async def test_catalog_is_public_and_cacheable(client):
    r = await client.get("/api/v1/catalog")
    assert r.status_code == 200 and "max-age" in r.headers["cache-control"]
    body = r.json()
    assert len(body["branches"]) == 21 and sum(len(b["variants"]) for b in body["branches"]) == 63
    assert {"kuvvet", "yoga"} <= set(body["sports"]) and body["max_goals"] == 2


# --- deletion: archive, restore, erase --------------------------------------------------------------


async def test_deleting_the_account_archives_it_and_signing_in_restores_it(client, outbox):
    email = _email()
    r = await _register(client, email)
    headers = _bearer(r)
    gone = await client.delete("/api/v1/me", headers=headers)
    assert gone.status_code == 200
    assert gone.json()["store_subscription"] is False
    assert "silinmek" in outbox[-1].subject and outbox[-1].to == email
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 401  # sessions ended
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": r.json()["refresh_token"]})
    ).status_code == 401

    back = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert back.status_code == 200 and back.json()["restored"] is True
    assert (await client.get("/api/v1/me", headers=_bearer(back))).status_code == 200
    again = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert again.json()["restored"] is False


async def test_a_wrong_password_does_not_restore_an_archived_account(client):
    email = _email()
    headers = _bearer(await _register(client, email))
    await client.delete("/api/v1/me", headers=headers)
    bad = await client.post("/api/v1/auth/login", json={"email": email, "password": "not the password"})
    assert bad.status_code == 401
    assert (await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})).json()["restored"]


async def test_login_after_the_window_fails_and_the_purge_erases_the_account(client):
    from sqlalchemy import select

    from src.database.db import SessionLocal
    from src.database.models import User
    from tests.factories import erase_archived

    email = _email()
    r = await _register(client, email)
    await client.delete("/api/v1/me", headers=_bearer(r))
    async with SessionLocal() as db:
        uid = await db.scalar(select(User.user_id).where(User.email == email))
    # inside the window nothing is erased
    assert await erase_archived(client, uid, days=5) == 0
    assert (await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})).status_code == 200
    await client.delete(
        "/api/v1/me",
        headers=_bearer(await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})),
    )
    assert await erase_archived(client, uid, days=31) == 1
    assert (await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})).status_code == 401
    async with SessionLocal() as db:
        assert await db.scalar(select(User.user_id).where(User.user_id == uid)) is None


async def test_an_archived_trainer_is_hidden_from_the_marketplace(client):

    from src.database.models import UserRole
    from tests.factories import make_user
    from tests.integration.test_trainers import approved_trainer

    _, admin = await make_user(role=UserRole.admin)
    trainer, headers, _ = await approved_trainer(client, admin)
    _, viewer = await make_user()
    assert str(trainer.user_id) in [t["user_id"] for t in (await client.get("/api/v1/trainers", headers=viewer)).json()]
    await client.delete("/api/v1/me", headers=headers)
    listed = (await client.get("/api/v1/trainers", headers=viewer)).json()
    assert str(trainer.user_id) not in [t["user_id"] for t in listed]
    assert (await client.get(f"/api/v1/trainers/{trainer.user_id}", headers=viewer)).status_code == 404


async def test_erase_now_needs_the_password_and_removes_everything(client):
    from sqlalchemy import select

    from src.database.db import SessionLocal
    from src.database.models import User

    email = _email()
    headers = _bearer(await _register(client, email))
    assert (
        await client.post("/api/v1/me/erase-now", json={"password": "nope nope nope"}, headers=headers)
    ).status_code == 401
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200  # still there
    assert (await client.post("/api/v1/me/erase-now", json={"password": PASSWORD}, headers=headers)).status_code == 204
    async with SessionLocal() as db:
        assert await db.scalar(select(User.user_id).where(User.email == email)) is None
    assert (await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})).status_code == 401


async def test_forgot_password_still_delivers_its_mail(client, outbox):
    """The mail is sent as a background task now (a slow SMTP server must not reveal the account)."""
    email = _email()
    await _register(client, email)
    outbox.clear()
    assert (await client.post("/api/v1/auth/password/forgot", json={"email": email})).status_code == 202
    assert len(outbox) == 1 and outbox[0].to == email
    outbox.clear()
    assert (await client.post("/api/v1/auth/password/forgot", json={"email": _email()})).status_code == 202
    assert outbox == []
