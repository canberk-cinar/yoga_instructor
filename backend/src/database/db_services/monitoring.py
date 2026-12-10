"""Turn events and feedback: writes, retention, and the aggregated summary."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Feedback, TurnEvent
from src.shared.constants import MONITORING_RETENTION_DAYS
from src.shared.errors import NotFoundError

log = logging.getLogger(__name__)


def _today() -> date:
    return datetime.now(UTC).date()


async def record_turn(db: AsyncSession, **values: Any) -> uuid.UUID | None:
    """Commits one event and returns its id. Never fails the chat turn: None if it cannot be written."""
    turn_id = uuid.uuid4()
    try:
        db.add(TurnEvent(turn_id=turn_id, created_on=_today(), **values))
        await db.commit()
    except SQLAlchemyError:
        log.exception("Turn event not recorded")
        await db.rollback()
        return None
    return turn_id


async def save_feedback(
    db: AsyncSession,
    *,
    turn_id: uuid.UUID | None,
    kind: str,
    reason: str | None,
    body_area: str | None,
    severity: str | None,
) -> None:
    """A second rating (or report) of the same turn replaces the first. Commits."""
    if turn_id is not None:
        # The row lock serializes concurrent feedback for one turn.
        found = await db.scalar(select(TurnEvent.turn_id).where(TurnEvent.turn_id == turn_id).with_for_update())
        if found is None:
            raise NotFoundError("Unknown turn")
        is_report = Feedback.kind == "discomfort"
        same_group = is_report if kind == "discomfort" else ~is_report
        await db.execute(delete(Feedback).where(Feedback.turn_id == turn_id, same_group))
    db.add(
        Feedback(
            turn_id=turn_id,
            created_on=_today(),
            kind=kind,
            reason=reason,
            body_area=body_area,
            severity=severity,
        )
    )
    await db.commit()


async def purge(db: AsyncSession, keep_days: int = MONITORING_RETENTION_DAYS) -> int:
    """Delete events and feedback older than the retention period. Commits."""
    before = _today() - timedelta(days=keep_days)
    await db.execute(delete(Feedback).where(Feedback.created_on < before))
    removed = await db.execute(delete(TurnEvent).where(TurnEvent.created_on < before).returning(TurnEvent.turn_id))
    count = len(removed.all())
    await db.commit()
    return count


async def summary(db: AsyncSession, days: int) -> dict[str, Any]:
    """Aggregates over the last `days` days (today included)."""
    since = _today() - timedelta(days=days - 1)
    turns = TurnEvent.created_on >= since
    rated = Feedback.created_on >= since

    async def counts(column, where) -> dict[str, int]:
        rows = await db.execute(select(column, func.count()).where(where, column.is_not(None)).group_by(column))
        return {str(key): n for key, n in rows.all()}

    total, retried, with_errors, removed, p50, p95 = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(TurnEvent.retrieval_attempts > 1),
                func.count().filter(func.cardinality(TurnEvent.error_nodes) > 0),
                func.coalesce(func.sum(TurnEvent.removed_claims), 0),
                func.percentile_cont(0.5).within_group(TurnEvent.duration_ms),
                func.percentile_cont(0.95).within_group(TurnEvent.duration_ms),
            ).where(turns)
        )
    ).one()
    guard = await db.execute(
        select(TurnEvent.guard_status, TurnEvent.guard_source, func.count())
        .where(turns, TurnEvent.guard_status != "ok")
        .group_by(TurnEvent.guard_status, TurnEvent.guard_source)
    )
    node = func.unnest(TurnEvent.error_nodes).label("node")
    failing = select(node).where(turns).subquery()
    errors_by_node = await db.execute(select(failing.c.node, func.count()).group_by(failing.c.node))
    reports = await db.execute(
        select(Feedback.body_area, Feedback.severity, func.count())
        .where(rated, Feedback.kind == "discomfort")
        .group_by(Feedback.body_area, Feedback.severity)
    )
    return {
        "since": since,
        "turns": total,
        "reply_kinds": await counts(TurnEvent.reply_kind, turns),
        "coaches": await counts(TurnEvent.coach, turns),
        "languages": await counts(TurnEvent.language, turns),
        "abstain_reasons": await counts(TurnEvent.abstain_reason, turns),
        "guard": [{"status": s, "source": src, "count": n} for s, src, n in guard.all()],
        "retrieval_retries": retried,
        "turns_with_errors": with_errors,
        "errors_by_node": dict(errors_by_node.all()),
        "removed_claims": removed,
        "duration_ms": {"p50": round(p50 or 0), "p95": round(p95 or 0)},
        "ratings": await counts(Feedback.kind, rated & (Feedback.kind != "discomfort")),
        "down_reasons": await counts(Feedback.reason, rated),
        "discomfort": [{"body_area": a, "severity": s, "count": n} for a, s, n in reports.all()],
    }
