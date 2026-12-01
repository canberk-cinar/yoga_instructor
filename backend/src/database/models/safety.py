"""Contraindication engine data (../../plan.md §4.2, §8.3)."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base
from src.database.models.enums import ReviewStatus


class RuleAction(enum.StrEnum):
    """Ordered from most to least restrictive: refer > exclude > modify > caution."""

    refer = "refer"
    exclude = "exclude"
    modify = "modify"
    caution = "caution"


class ApprovedWarning(Base):
    """A user-facing warning text. Shown only when review_status = approved."""

    __tablename__ = "approved_warnings"

    warning_key: Mapped[str] = mapped_column(Text, primary_key=True)  # "hypertension.inversion.exclude"
    text_tr: Mapped[str] = mapped_column(Text)
    # Four-eyes: whoever wrote (or last edited) the text cannot approve it.
    authored_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    text_en_source: Mapped[str | None] = mapped_column(Text)
    source_chunk_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), server_default="{}")
    review_status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status_t", create_type=False), server_default=ReviewStatus.pending.value
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class ContraindicationRule(Base):
    """condition x (pose | risk tag) -> action. Only approved rules are used in production.

    rule_id is deterministic (uuid5 of condition, target, action, basis) so reloading the
    seed or re-running extraction updates rows instead of duplicating them."""

    __tablename__ = "contraindication_rules"
    __table_args__ = (
        CheckConstraint("term_id IS NOT NULL OR risk_tag IS NOT NULL", name="has_target"),
        CheckConstraint("basis IN ('corpus', 'design_matrix', 'expert')", name="basis_valid"),
        Index("ix_rules_lookup", "condition_code", "review_status"),
    )

    rule_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    term_id: Mapped[str | None] = mapped_column(Text, ForeignKey("glossary.term_id"))
    risk_tag: Mapped[str | None] = mapped_column(Text)
    condition_code: Mapped[str] = mapped_column(Text, ForeignKey("conditions.condition_code"))
    action: Mapped[RuleAction] = mapped_column(Enum(RuleAction, name="rule_action_t"))
    warning_key: Mapped[str | None] = mapped_column(Text, ForeignKey("approved_warnings.warning_key"))
    modification_term_id: Mapped[str | None] = mapped_column(Text, ForeignKey("glossary.term_id"))
    applies_when: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    basis: Mapped[str] = mapped_column(Text)
    evidence_text: Mapped[str | None] = mapped_column(Text)  # the source sentence, for the reviewer
    source_chunk_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), server_default="{}")
    review_status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status_t", create_type=False), server_default=ReviewStatus.pending.value
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
