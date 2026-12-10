"""W2: thread list, conversation replay, quota meter, coach in the turn metrics."""

import pytest

from src.config import get_settings
from tests.factories import make_user
from tests.integration.test_chat_api import make_agent


@pytest.fixture
def app_state(client):
    app = client._transport.app
    app.state.agent = make_agent()
    yield app.state
    app.state.agent = None


async def test_threads_are_listed_per_user_and_coach(client, app_state):
    _, headers = await make_user()
    _, other = await make_user()
    a = (await client.post("/api/v1/chat", json={"message": "Merhaba", "coach": "lina"}, headers=headers)).json()
    b = (await client.post("/api/v1/chat", json={"message": "Merhaba", "coach": "atlas"}, headers=headers)).json()
    await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=other)

    mine = (await client.get("/api/v1/chat/threads", headers=headers)).json()
    assert [t["thread_id"] for t in mine] == [b["thread_id"], a["thread_id"]]  # newest first
    atlas = (await client.get("/api/v1/chat/threads?coach=atlas", headers=headers)).json()
    assert [t["coach"] for t in atlas] == ["atlas"]


async def test_history_replays_masked_user_lines_and_redacts_emergencies(client, app_state):
    _, headers = await make_user()
    tid = (await client.post("/api/v1/chat", json={"message": "Merhaba, ben ali@example.com"}, headers=headers)).json()[
        "thread_id"
    ]
    await client.post("/api/v1/chat", json={"message": "Göğsümde şiddetli ağrı var", "thread_id": tid}, headers=headers)
    history = (await client.get(f"/api/v1/chat/threads/{tid}/messages", headers=headers)).json()
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert "ali@example.com" not in history[0]["content"]  # PII was masked before it was stored
    assert history[2] == {"role": "user", "content": "", "redacted": True}  # emergency line never stored
    assert "112" in history[3]["content"]

    _, stranger = await make_user()
    assert (await client.get(f"/api/v1/chat/threads/{tid}/messages", headers=stranger)).status_code == 404


async def test_quota_meter_counts_chat_turns(client, app_state, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_daily_request_limit", 5)
    _, headers = await make_user()
    empty = (await client.get("/api/v1/me/quota", headers=headers)).json()
    assert empty == {"used": 0, "limit": 5, "remaining": 5, "resets_at": None}
    await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=headers)
    q = (await client.get("/api/v1/me/quota", headers=headers)).json()
    assert q["used"] == 1 and q["remaining"] == 4 and q["resets_at"] is not None


async def test_metrics_count_turns_per_coach(client, app_state, admin):
    _, headers = await make_user()
    await client.post("/api/v1/chat", json={"message": "Merhaba", "coach": "tempo"}, headers=headers)
    metrics = (await client.get("/api/v1/admin/metrics?days=1", headers=admin)).json()
    assert metrics["coaches"].get("tempo", 0) >= 1
