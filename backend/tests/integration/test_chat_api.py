import uuid

import pytest

from src.agents.graph import ChatAgent
from src.agents.shared.fake_llm import FakeLLMProvider
from src.agents.shared.runtime import AgentContext
from src.composition import agent_ports
from src.config import get_settings
from src.services.privacy.conditions import ConditionCoder, load_seed


def make_agent(app_state):
    coder = ConditionCoder(load_seed()[1])
    return ChatAgent(AgentContext(**agent_ports(None), llm=FakeLLMProvider(), coder=coder))


@pytest.fixture
def admin():
    return {"X-Admin-Token": get_settings().admin_token.get_secret_value()}


@pytest.fixture
def app_state(client):
    app = client._transport.app
    yield app.state
    app.state.agent = None


async def test_chat_disabled_without_llm(client, app_state, admin):
    app_state.agent = None
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=admin)
    assert r.status_code == 503


async def test_chat_requires_admin(client):
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"})
    assert r.status_code == 401


async def test_chat_turns_share_a_thread(client, app_state, admin):
    app_state.agent = make_agent(app_state)
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=admin)
    body = r.json()
    assert r.status_code == 200 and body["reply_kind"] == "fallback" and body["intent"] == "chitchat"
    tid = body["thread_id"]
    r2 = await client.post(
        "/api/v1/chat", json={"message": "Göğsümde şiddetli ağrı var", "thread_id": tid}, headers=admin
    )
    assert r2.json()["thread_id"] == tid and r2.json()["reply_kind"] == "emergency"
    bad = await client.post("/api/v1/chat", json={"message": "x", "thread_id": "../etc"}, headers=admin)
    assert bad.status_code == 422


async def test_thread_of_another_user_is_not_found(client, app_state, admin):
    app_state.agent = make_agent(app_state)
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    tid = (await client.post("/api/v1/chat", json={"message": "Merhaba", "user_id": a}, headers=admin)).json()[
        "thread_id"
    ]
    r = await client.post("/api/v1/chat", json={"message": "Merhaba", "user_id": b, "thread_id": tid}, headers=admin)
    assert r.status_code == 404
    r = await client.post("/api/v1/chat", json={"message": "Merhaba", "thread_id": tid}, headers=admin)
    assert r.status_code == 404  # anonymous cannot continue a user's thread either


async def test_consent_lifecycle_and_erasure(client, app_state, admin):
    app_state.agent = make_agent(app_state)
    uid = str(uuid.uuid4())
    texts = (await client.get("/api/v1/consent-texts", headers=admin)).json()
    assert {t["scope"] for t in texts} == {"health_data", "cross_border_llm"} and "TASLAK" in texts[0]["text"]

    bad = {"scope": "health_data", "text_version": texts[0]["version"], "text_sha256": "0" * 64}
    assert (await client.post(f"/api/v1/users/{uid}/consents", json=bad, headers=admin)).status_code == 409

    for t in texts:
        r = await client.post(
            f"/api/v1/users/{uid}/consents",
            headers=admin,
            json={"scope": t["scope"], "text_version": t["version"], "text_sha256": t["sha256"]},
        )
        assert r.status_code == 201
    assert r.json()["health_processing_allowed"] is True

    body = (
        await client.post(
            "/api/v1/chat",
            headers=admin,
            json={"message": "Tansiyonum yüksek, baş duruşu yapabilir miyim?", "user_id": uid},
        )
    ).json()
    assert body["privacy"]["consented"] is True and body["privacy"]["conditions"] == ["hypertension"]
    tid = body["thread_id"]

    r = await client.delete(f"/api/v1/users/{uid}/consents/health_data", headers=admin)
    assert r.json() == {"withdrawn": 1, "threads_deleted": 1}
    status = (await client.get(f"/api/v1/users/{uid}/consents", headers=admin)).json()
    assert status["health_processing_allowed"] is False and "health_data" not in status["scopes"]
    snapshot = await app_state.agent.graph.aget_state({"configurable": {"thread_id": tid}})
    assert not snapshot.values  # checkpoint gone
    r = await client.delete(f"/api/v1/chat/threads/{tid}", headers=admin)
    assert r.status_code == 404  # ownership row gone too
