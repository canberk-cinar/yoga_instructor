"""Turn events, feedback and the admin metrics, through the API."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select

from src.database.db import SessionLocal
from src.database.db_services import monitoring as monitoring_db
from src.database.models import Feedback, TurnEvent
from tests.integration.test_chat_api import make_agent


@pytest.fixture
async def clean(test_database):
    async with SessionLocal() as db:
        await db.execute(delete(Feedback))
        await db.execute(delete(TurnEvent))
        await db.commit()


@pytest.fixture
def app_state(client):
    app = client._transport.app
    yield app.state
    app.state.agent = None


async def _count(model) -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model))


async def _turn(client, app_state, headers, message: str) -> dict:
    app_state.agent = make_agent()
    response = await client.post("/api/v1/chat", json={"message": message}, headers=headers)
    assert response.status_code == 200
    return response.json()


async def test_a_turn_is_recorded_without_anything_that_names_the_user(client, app_state, member, clean):
    body = await _turn(client, app_state, member, "Göğsümde şiddetli ağrı var")
    async with SessionLocal() as db:
        event = await db.get(TurnEvent, uuid.UUID(body["turn_id"]))
    assert (event.reply_kind, event.guard_status, event.guard_source) == ("emergency", "emergency", "rules")
    assert event.created_on == datetime.now(UTC).date()
    columns = set(TurnEvent.__table__.columns.keys()) | set(Feedback.__table__.columns.keys())
    assert not columns & {"user_id", "thread_id", "message", "text", "created_at"}


async def test_ratings_replace_each_other_and_a_report_stands_beside_them(client, app_state, member, clean):
    turn = (await _turn(client, app_state, member, "Merhaba"))["turn_id"]

    async def send(**body):
        return await client.post("/api/v1/feedback", json={"turn_id": turn, **body}, headers=member)

    assert (await send(kind="up")).status_code == 201
    down = await send(kind="down", reason="unsafe")
    assert down.status_code == 201 and down.json() == {"advice": None}
    report = await send(kind="discomfort", body_area="neck", severity="severe", language="en")
    assert "112" in report.json()["advice"]
    assert await _count(Feedback) == 2


async def test_a_report_needs_no_turn(client, member, clean):
    body = {"kind": "discomfort", "body_area": "knee", "severity": "mild"}
    response = await client.post("/api/v1/feedback", json=body, headers=member)
    assert response.status_code == 201 and "sağlık" in response.json()["advice"]


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "up"},  # a rating needs a turn
        {"kind": "up", "turn_id": str(uuid.uuid4()), "reason": "wrong"},
        {"kind": "discomfort", "body_area": "neck"},
        {"kind": "discomfort", "body_area": "my neck hurts since Monday", "severity": "mild"},
    ],
)
async def test_invalid_feedback_is_rejected(client, member, body):
    assert (await client.post("/api/v1/feedback", json=body, headers=member)).status_code == 422


async def test_feedback_needs_login_and_a_known_turn(client, member):
    body = {"kind": "up", "turn_id": str(uuid.uuid4())}
    assert (await client.post("/api/v1/feedback", json=body)).status_code == 401
    assert (await client.post("/api/v1/feedback", json=body, headers=member)).status_code == 404


async def test_metrics_aggregate_for_admins_only(client, app_state, admin, member, clean):
    first = await _turn(client, app_state, member, "Merhaba")
    await _turn(client, app_state, member, "Göğsümde şiddetli ağrı var")
    await client.post("/api/v1/feedback", json={"turn_id": first["turn_id"], "kind": "up"}, headers=member)
    report = {"kind": "discomfort", "body_area": "neck", "severity": "mild"}
    await client.post("/api/v1/feedback", json=report, headers=member)

    assert (await client.get("/api/v1/admin/metrics", headers=member)).status_code == 403
    body = (await client.get("/api/v1/admin/metrics?days=1", headers=admin)).json()
    assert body["turns"] == 2 and body["reply_kinds"] == {"fallback": 1, "emergency": 1}
    assert body["guard"] == [{"status": "emergency", "source": "rules", "count": 1}]
    assert body["ratings"] == {"up": 1}
    assert body["discomfort"] == [{"body_area": "neck", "severity": "mild", "count": 1}]
    assert body["duration_ms"]["p95"] >= body["duration_ms"]["p50"]


async def test_chat_still_answers_when_the_event_cannot_be_written(clean):
    async with SessionLocal() as db:
        # reply_kind is NOT NULL: the insert fails inside record_turn
        assert await monitoring_db.record_turn(db, reply_kind=None) is None
    assert await _count(TurnEvent) == 0


async def test_old_rows_are_purged(clean):
    old = datetime.now(UTC).date() - timedelta(days=91)
    values = {
        "reply_kind": "answer",
        "language": "tr",
        "guard_status": "ok",
        "guard_source": "rules",
        "retrieval_attempts": 1,
        "removed_claims": 0,
        "error_nodes": ["qa"],
        "duration_ms": 5,
    }
    async with SessionLocal() as db:
        db.add(TurnEvent(turn_id=uuid.uuid4(), created_on=old, **values))
        await db.commit()
        kept = await monitoring_db.record_turn(db, **values)
        assert await monitoring_db.purge(db) == 1
        summary = await monitoring_db.summary(db, 7)
    assert kept and await _count(TurnEvent) == 1
    assert summary["errors_by_node"] == {"qa": 1} and summary["turns_with_errors"] == 1
