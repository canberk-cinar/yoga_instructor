"""Accounts: registration, login, refresh rotation and reuse, logout, roles, quota, rate limit,
account deletion."""

import uuid

import pytest
from sqlalchemy import func, select

from src.agents.graph import ChatAgent
from src.agents.shared.fake_llm import FakeLLMProvider
from src.agents.shared.runtime import AgentContext
from src.composition import agent_ports
from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import rate_limit as rate_limit_db
from src.database.models import ChatThread, Consent, RefreshToken, User
from tests.factories import PASSWORD, erase_archived, make_user


def _email() -> str:
    return f"{uuid.uuid4().hex[:10]}@Example.COM"


async def _register(client, email=None, password=PASSWORD):
    return await client.post(
        "/api/v1/auth/register", json={"email": email or _email(), "password": password, "accept_terms": True}
    )


async def test_register_login_me(client):
    email = _email()
    r = await _register(client, email)
    assert r.status_code == 201 and r.json()["token_type"] == "bearer"
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["user"]["email"] == email.lower() and me.json()["user"]["role"] == "member"
    assert (await _register(client, email.upper())).status_code == 409  # e-mail is case-insensitive
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        {"password": "short", "accept_terms": True},
        {"password": PASSWORD, "accept_terms": False},
        {"password": PASSWORD},
    ],
)
async def test_register_validation(client, payload):
    r = await client.post("/api/v1/auth/register", json={"email": _email(), **payload})
    assert r.status_code == 422


async def test_login_does_not_reveal_which_part_is_wrong(client):
    email = _email()
    await _register(client, email)
    wrong_pw = await client.post("/api/v1/auth/login", json={"email": email, "password": "wrong password"})
    no_user = await client.post("/api/v1/auth/login", json={"email": _email(), "password": PASSWORD})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json() == {"detail": "Invalid e-mail or password"}


async def test_refresh_rotates_and_reuse_revokes_the_family(client):
    tokens = (await _register(client)).json()
    first = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert first.status_code == 200 and first.json()["refresh_token"] != tokens["refresh_token"]
    # the old token comes back (copied): rejected, and the new one dies with it
    reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reuse.status_code == 401 and "ended" in reuse.json()["detail"]
    after = await client.post("/api/v1/auth/refresh", json={"refresh_token": first.json()["refresh_token"]})
    assert after.status_code == 401


async def test_access_token_is_not_a_refresh_token(client):
    tokens = (await _register(client)).json()
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert r.status_code == 401
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert me.status_code == 401


async def test_logout_ends_the_login(client):
    tokens = (await _register(client)).json()
    assert (
        await client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    ).status_code == 204
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401


async def test_members_cannot_use_admin_endpoints(client, member, admin):
    assert (await client.get("/api/v1/documents", headers=member)).status_code == 403
    assert (await client.get("/api/v1/documents", headers=admin)).status_code == 200


async def test_register_never_creates_an_admin(client):
    r = await client.post(
        "/api/v1/auth/register", json={"email": _email(), "password": PASSWORD, "accept_terms": True, "role": "admin"}
    )
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["user"]["role"] == "member"


@pytest.fixture
def chat_agent(client):
    app = client._transport.app
    app.state.agent = ChatAgent(AgentContext(**agent_ports(None), llm=FakeLLMProvider()))
    yield app.state.agent
    app.state.agent = None


async def test_daily_llm_quota(client, chat_agent, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_daily_request_limit", 2)
    _, headers = await make_user()
    for _ in range(2):
        assert (await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=headers)).status_code == 200
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=headers)
    assert r.status_code == 429 and "limit" in r.json()["detail"]
    _, other = await make_user()  # per user
    assert (await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=other)).status_code == 200


async def test_login_rate_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    # Pin the limiter's clock mid-minute: eleven bcrypt logins can otherwise straddle a window boundary.
    from datetime import UTC, datetime

    from src.routes import deps

    fixed = datetime(2026, 12, 10, 12, 0, 30, tzinfo=UTC)

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[override]
            return fixed

    monkeypatch.setattr(deps, "datetime", _Clock)
    await rate_limit_db.reset()
    try:
        responses = [
            await client.post("/api/v1/auth/login", json={"email": _email(), "password": "x"}) for _ in range(11)
        ]
    finally:
        await rate_limit_db.reset()
    assert [r.status_code for r in responses[:10]] == [401] * 10 and responses[10].status_code == 429
    assert 1 <= int(responses[10].headers["Retry-After"]) <= 60


async def test_delete_account_erases_everything(client, chat_agent):
    user, headers = await make_user()
    texts = (await client.get("/api/v1/consent-texts")).json()
    for t in texts:
        await client.post(
            "/api/v1/me/consents",
            headers=headers,
            json={"scope": t["scope"], "text_version": t["version"], "text_sha256": t["sha256"]},
        )
    tid = (await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=headers)).json()["thread_id"]
    assert (await client.delete("/api/v1/me", headers=headers)).status_code == 200
    assert await erase_archived(client, user.user_id) == 1

    async with SessionLocal() as db:
        left = {
            m.__tablename__: await db.scalar(select(func.count()).select_from(m).where(m.user_id == user.user_id))
            for m in (User, Consent, ChatThread, RefreshToken)
        }
    assert left == {"users": 0, "consents": 0, "chat_threads": 0, "refresh_tokens": 0}
    assert not (await chat_agent.graph.aget_state({"configurable": {"thread_id": tid}})).values
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 401  # token of a deleted user
