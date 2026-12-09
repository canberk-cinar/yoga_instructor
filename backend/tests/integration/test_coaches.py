"""Coach choice: catalog, thread binding, and what a coach without sources or health matrix does."""

import pytest

from src.shared.coaches import COACHES
from tests.factories import make_user
from tests.integration.test_chat_api import make_agent


@pytest.fixture
def app_state(client):
    app = client._transport.app
    yield app.state
    app.state.agent = None


async def test_catalog_lists_every_coach(client):
    r = await client.get("/api/v1/coaches")
    assert r.status_code == 200
    by_slug = {c["slug"]: c for c in r.json()}
    assert list(by_slug) == list(COACHES)
    assert by_slug["lina"]["personal_health"] is True and by_slug["lina"]["lesson_plans"] is True
    assert by_slug["atlas"]["ready"] is False and by_slug["atlas"]["personal_health"] is False
    assert by_slug["tempo"]["focus"]["tr"] == "Koşu & kondisyon"


async def test_thread_is_bound_to_its_coach(client, app_state):
    app_state.agent = make_agent()
    _, headers = await make_user()
    first = (await client.post("/api/v1/chat", json={"message": "Merhaba", "coach": "atlas"}, headers=headers)).json()
    assert first["coach"] == "atlas"
    tid = first["thread_id"]
    same = await client.post("/api/v1/chat", json={"message": "Selam", "thread_id": tid}, headers=headers)
    assert same.json()["coach"] == "atlas"  # omitted -> the thread's coach
    other = await client.post(
        "/api/v1/chat", json={"message": "Selam", "thread_id": tid, "coach": "lina"}, headers=headers
    )
    assert other.status_code == 409 and "atlas" in other.json()["detail"]


async def test_default_coach_and_unknown_coach(client, app_state):
    app_state.agent = make_agent()
    _, headers = await make_user()
    assert (await client.post("/api/v1/chat", json={"message": "Merhaba"}, headers=headers)).json()["coach"] == "lina"
    bad = await client.post("/api/v1/chat", json={"message": "Merhaba", "coach": "zeus"}, headers=headers)
    assert bad.status_code == 422


async def test_coach_without_sources_answers_locally(client, app_state):
    app_state.agent = make_agent()
    _, headers = await make_user()
    r = await client.post("/api/v1/chat", json={"message": "Kaç set yapmalıyım?", "coach": "atlas"}, headers=headers)
    body = r.json()
    assert body["reply_kind"] == "abstain" and "Atlas" in body["reply"] and "henüz" in body["reply"]
    assert body["citations"] == []


async def test_emergency_still_handled_by_every_coach(client, app_state):
    app_state.agent = make_agent()
    _, headers = await make_user()
    for slug in ("atlas", "tempo", "nova"):
        r = await client.post(
            "/api/v1/chat", json={"message": "Göğsümde şiddetli ağrı var", "coach": slug}, headers=headers
        )
        assert r.json()["reply_kind"] == "emergency", slug


@pytest.mark.parametrize("slug", ["atlas", "tempo", "nova"])
async def test_other_coaches_do_not_use_health_conditions(client, app_state, slug):
    app_state.agent = make_agent()
    _, headers = await make_user()
    r = await client.post(
        "/api/v1/chat",
        json={"message": "Yüksek tansiyonum var, antrenman yapabilir miyim?", "coach": slug},
        headers=headers,
    )
    body = r.json()
    assert body["reply_kind"] == "general_mode" and COACHES[slug].name in body["reply"]
    assert body["citations"] == []
