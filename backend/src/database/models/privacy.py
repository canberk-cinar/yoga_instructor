"""Privacy layer (../../plan.md §8.8): health conditions, consents, chat-thread ownership."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base
from src.database.models.enums import ReviewStatus


class Condition(Base):
    """A health condition users may state. Loaded from seeds/conditions.yaml; pending review."""

    __tablename__ = "conditions"

    condition_code: Mapped[str] = mapped_column(Text, primary_key=True)  # "hypertension"
    tr_label: Mapped[str] = mapped_column(Text)
    en_label: Mapped[str] = mapped_column(Text)
    tr_aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    en_aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    is_red_flag: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    review_status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status_t", create_type=False), server_default=ReviewStatus.pending.value
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seed_version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Consent(Base):
    """One grant of one scope. Append-only except `withdrawn_at` (audit trail, KVKK m.10).

    The active consent for (user, scope) is the latest row with granted and no withdrawn_at."""

    __tablename__ = "consents"
    __table_args__ = (
        CheckConstraint("scope IN ('health_data', 'cross_border_llm')", name="scope_valid"),
        Index("ix_consents_user_scope", "user_id", "scope", "granted_at"),
    )

    consent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    scope: Mapped[str] = mapped_column(Text)
    text_version: Mapped[str] = mapped_column(Text)
    text_sha256: Mapped[str] = mapped_column(Text)
    granted: Mapped[bool] = mapped_column(Boolean)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_meta: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))


class ChatThread(Base):
    """Which user owns which agent thread, so a user's conversations can be erased."""

    __tablename__ = "chat_threads"

    thread_id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    coach: Mapped[str] = mapped_column(String(16), server_default="lina")  # fixed for the thread's life
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
