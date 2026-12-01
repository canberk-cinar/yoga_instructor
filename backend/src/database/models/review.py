"""Expert review audit trail (../../plan.md §8.3 step 3, Phase 4 "uzman inceleme paneli")."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base
from src.database.models.enums import ReviewDecisionKind


class ReviewDecision(Base):
    """One row per decision; append-only (never updated or deleted by the app).

    `changes` holds what the reviewer edited together with the decision (e.g. a rule's action or
    a warning text), before -> after, so the target's history can be reconstructed."""

    __tablename__ = "review_decisions"
    __table_args__ = (
        CheckConstraint("target_type IN ('rule', 'warning', 'condition', 'glossary')", name="target_type_valid"),
        Index("ix_review_decisions_target", "target_type", "target_id", "created_at"),
    )

    decision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    target_type: Mapped[str] = mapped_column(String(16))
    target_id: Mapped[str] = mapped_column(String(128))  # rule uuid, warning_key, condition_code, term_id
    decision: Mapped[ReviewDecisionKind] = mapped_column(Enum(ReviewDecisionKind, name="review_decision_t"))
    # SET NULL keeps the decision when a reviewer's account is deleted (the audit outlives the account).
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL"), index=True
    )
    reviewer_expertise: Mapped[str] = mapped_column(String(32))  # as it was at decision time
    note: Mapped[str | None] = mapped_column(Text)
    changes: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
