"""Shorts studio (W9b): a trainer's uploaded lesson video (source), the clips cut from it and the
consent of the members who appear in a clip."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

SOURCE_STATUSES = ("uploaded", "analyzing", "ready", "failed", "expired")
CLIP_STATUSES = ("queued", "rendering", "ready", "failed")
CAPTION_STYLES = ("bold", "minimal", "none")
AUDIO_MODES = ("original", "muted")
CONSENT_STATUSES = ("pending", "approved", "declined")


class ShortsSource(Base):
    """The raw video is kept `shorts_raw_retention_days`, then deleted (status expired; clips stay)."""

    __tablename__ = "shorts_sources"
    __table_args__ = (
        CheckConstraint(f"status IN {SOURCE_STATUSES}", name="status_valid"),
        Index("ix_shorts_sources_owner", "owner_id", "created_at"),
        Index("ix_shorts_sources_status", "status"),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), server_default="uploaded")
    storage_key: Mapped[str | None] = mapped_column(String(200))  # NULL once the raw file is deleted
    size_bytes: Mapped[int] = mapped_column(Integer)
    duration_s: Mapped[float | None] = mapped_column(Float)
    highlights: Mapped[list] = mapped_column(JSONB, server_default="[]")
    error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    raw_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ShortsClip(Base):
    """`solo`: the trainer declares only they appear. Otherwise `consents_requested` members must all
    approve before the clip can be downloaded or shown on the portfolio."""

    __tablename__ = "shorts_clips"
    __table_args__ = (
        CheckConstraint(f"status IN {CLIP_STATUSES}", name="status_valid"),
        CheckConstraint(f"style IN {CAPTION_STYLES}", name="style_valid"),
        CheckConstraint(f"audio IN {AUDIO_MODES}", name="audio_valid"),
        CheckConstraint("end_s > start_s AND end_s - start_s <= 60.01", name="range_valid"),
        Index("ix_shorts_clips_owner", "owner_id", "created_at"),
        Index("ix_shorts_clips_status", "status"),
    )

    clip_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shorts_sources.source_id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(120))
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    hook: Mapped[str] = mapped_column(String(80), server_default="")
    caption: Mapped[str] = mapped_column(String(120), server_default="")
    style: Mapped[str] = mapped_column(String(8), server_default="bold")
    audio: Mapped[str] = mapped_column(String(8), server_default="original")
    solo: Mapped[bool] = mapped_column(Boolean, server_default="false")
    consents_requested: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    portfolio: Mapped[bool] = mapped_column(Boolean, server_default="false")
    status: Mapped[str] = mapped_column(String(10), server_default="queued")
    storage_key: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShortsConsent(Base):
    __tablename__ = "shorts_consents"
    __table_args__ = (
        CheckConstraint(f"status IN {CONSENT_STATUSES}", name="status_valid"),
        Index("ux_shorts_consents_clip_member", "clip_id", "member_id", unique=True),
        Index("ix_shorts_consents_member", "member_id", "status"),
    )

    consent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    clip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shorts_clips.clip_id", ondelete="CASCADE")
    )
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
