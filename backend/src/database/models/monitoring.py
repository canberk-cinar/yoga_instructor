"""Monitoring and feedback, deliberately not linked to anyone.

No user, thread or message text; only the DAY is stored, because a timestamp could be matched
against llm_request_logs (user, time). Insertion order still allows correlation for someone with
raw database access, so treat the rows as pseudonymous, not anonymous.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base
from src.shared.constants import BODY_AREAS, FEEDBACK_KINDS, FEEDBACK_REASONS, SEVERITIES


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class TurnEvent(Base):
    """What one chat turn did (outcome and cost), for the aggregated metrics."""

    __tablename__ = "turn_events"

    turn_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    created_on: Mapped[date] = mapped_column(Date, index=True)
    reply_kind: Mapped[str] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(2))
    intent: Mapped[str | None] = mapped_column(String(32))
    guard_status: Mapped[str] = mapped_column(String(16))
    guard_source: Mapped[str] = mapped_column(String(16))
    route_source: Mapped[str | None] = mapped_column(String(8))
    retrieval_attempts: Mapped[int] = mapped_column(Integer)
    abstain_reason: Mapped[str | None] = mapped_column(String(64))
    removed_claims: Mapped[int] = mapped_column(Integer)
    error_nodes: Mapped[list[str]] = mapped_column(ARRAY(String(32)))
    duration_ms: Mapped[int] = mapped_column(Integer)
    model: Mapped[str | None] = mapped_column(String(64))
    coach: Mapped[str | None] = mapped_column(String(16))  # which coach answered (no user link)


class Feedback(Base):
    """A rating of a turn, or a report of pain / discomfort. Fixed choices only: no free text."""

    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint(_one_of("kind", FEEDBACK_KINDS), name="kind_valid"),
        CheckConstraint(f"reason IS NULL OR {_one_of('reason', FEEDBACK_REASONS)}", name="reason_valid"),
        CheckConstraint(f"body_area IS NULL OR {_one_of('body_area', BODY_AREAS)}", name="body_area_valid"),
        CheckConstraint(f"severity IS NULL OR {_one_of('severity', SEVERITIES)}", name="severity_valid"),
        # one rating and one discomfort report per turn
        Index("uq_feedback_rating", "turn_id", unique=True, postgresql_where=text("kind <> 'discomfort'")),
        Index("uq_feedback_discomfort", "turn_id", unique=True, postgresql_where=text("kind = 'discomfort'")),
    )

    feedback_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    turn_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("turn_events.turn_id", ondelete="CASCADE")
    )
    created_on: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(24))
    body_area: Mapped[str | None] = mapped_column(String(24))
    severity: Mapped[str | None] = mapped_column(String(8))
