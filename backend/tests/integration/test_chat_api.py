"""Chat and consent through the API, as signed-in users."""

import pytest

from src.agents.graph import ChatAgent
from src.agents.shared.fake_llm import FakeLLMProvider
from src.agents.shared.runtime import AgentContext
from src.composition import agent_ports
from src.services.privacy.conditions import ConditionCoder, load_seed
from tests.factories import make_user


def make_agent():
    coder = ConditionCoder(load_seed()[1])
    return ChatAgent(AgentContext(**agent_ports(None), llm=FakeLLMProvider(), coder=coder))


@pytest.fixture
def app_state(client):
    app = client._transport.app
    yield app.state
    app.state.agent = None


async def test_chat_disabled_without_llm(client, app_state, member):
    app_state.agent = None
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=member)
    assert r.status_code == 503


async def test_chat_requires_login(client):
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"})
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer"


async def test_chat_turns_share_a_thread(client, app_state, member):
    app_state.agent = make_agent()
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=member)
    body = r.json()
    assert r.status_code == 200 and body["reply_kind"] == "fallback" and body["intent"] == "chitchat"
    tid = body["thread_id"]
    r2 = await client.post(
        "/api/v1/chat", json={"message": "Göğsümde şiddetli ağrı var", "thread_id": tid}, headers=member
    )
    assert r2.json()["thread_id"] == tid and r2.json()["reply_kind"] == "emergency"
    bad = await client.post("/api/v1/chat", json={"message": "x", "thread_id": "../etc"}, headers=member)
    assert bad.status_code == 422


async def test_thread_of_another_user_is_not_found(client, app_state):
    app_state.agent = make_agent()
    _, alice = await make_user()
    _, bob = await make_user()
    tid = (await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=alice)).json()["thread_id"]
    r = await client.post("/api/v1/chat", json={"message": "Merhaba", "thread_id": tid}, headers=bob)
    assert r.status_code == 404
    assert (await client.delete(f"/api/v1/chat/threads/{tid}", headers=bob)).status_code == 404
    assert (await client.delete(f"/api/v1/chat/threads/{tid}", headers=alice)).status_code == 204


async def test_consent_lifecycle_and_erasure(client, app_state, admin):
    app_state.agent = make_agent()
    user, me = await make_user()
    texts = (await client.get("/api/v1/consent-texts")).json()  # public: shown before registering
    assert {t["scope"] for t in texts} == {"health_data", "cross_border_llm"} and "TASLAK" in texts[0]["text"]

    bad = {"scope": "health_data", "text_version": texts[0]["version"], "text_sha256": "0" * 64}
    assert (await client.post("/api/v1/me/consents", json=bad, headers=me)).status_code == 409

    for t in texts:
        r = await client.post(
            "/api/v1/me/consents",
            headers=me,
            json={"scope": t["scope"], "text_version": t["version"], "text_sha256": t["sha256"]},
        )
        assert r.status_code == 201
    assert r.json()["health_processing_allowed"] is True

    msg = {"message": "Tansiyonum yüksek, baş duruşu yapabilir miyim?"}
    body = (await client.post("/api/v1/chat", headers=me, json=msg)).json()
    assert body["privacy"]["consented"] is True and body["privacy"]["conditions"] == ["hypertension"]
    tid = body["thread_id"]

    # an admin can see the status, not grant consent for the user
    status = (await client.get(f"/api/v1/users/{user.user_id}/consents", headers=admin)).json()
    assert status["health_processing_allowed"] is True

    r = await client.delete("/api/v1/me/consents/health_data", headers=me)
    assert r.json() == {"withdrawn": 1, "threads_deleted": 1}
    status = (await client.get("/api/v1/me/consents", headers=me)).json()
    assert status["health_processing_allowed"] is False and "health_data" not in status["scopes"]
    snapshot = await app_state.agent.graph.aget_state({"configurable": {"thread_id": tid}})
    assert not snapshot.values  # checkpoint gone
    assert (await client.delete(f"/api/v1/chat/threads/{tid}", headers=me)).status_code == 404
