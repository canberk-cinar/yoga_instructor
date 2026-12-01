import pytest

from src.agent.graph import AgentContext
from src.agent.service import ChatAgent
from src.config import get_settings
from src.llm.fake import FakeLLMProvider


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
    app_state.agent = ChatAgent(AgentContext(sessionmaker=app_state.sessionmaker, llm=FakeLLMProvider()))
    r = await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=admin)
    body = r.json()
    assert r.status_code == 200 and body["reply_kind"] == "fallback" and body["intent"] == "chitchat"
    tid = body["thread_id"]
    r2 = await client.post("/api/v1/chat", json={"message": "Göğsümde şiddetli ağrı var", "thread_id": tid}, headers=admin)
    assert r2.json()["thread_id"] == tid and r2.json()["reply_kind"] == "emergency"
    bad = await client.post("/api/v1/chat", json={"message": "x", "thread_id": "../etc"}, headers=admin)
    assert bad.status_code == 422
