"""Account extras: the profile collected by onboarding and settings, and one-time e-mail codes."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base


class UserProfile(Base):
    """One row per user. Choices are slugs from src/shared/catalog.py (validated by the schema).

    `pain_areas` is health data: written only with an active health_data consent and cleared when that
    consent is withdrawn (db_services/profile.py)."""

    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint("days_per_week IS NULL OR days_per_week BETWEEN 1 AND 7", name="days_range"),
        CheckConstraint("session_minutes IS NULL OR session_minutes BETWEEN 15 AND 120", name="minutes_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    signup_intent: Mapped[str] = mapped_column(String(16), server_default="member")  # member | trainer
    goals: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    level: Mapped[str | None] = mapped_column(String(8))
    days_per_week: Mapped[int | None] = mapped_column(SmallInteger)
    session_minutes: Mapped[int | None] = mapped_column(SmallInteger)
    pain_areas: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    sports: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    place: Mapped[str | None] = mapped_column(String(8))
    equipment: Mapped[dict[str, str | None]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    coach: Mapped[str | None] = mapped_column(String(16))
    city: Mapped[str | None] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(32))
    locale: Mapped[str] = mapped_column(String(2), server_default="tr")
    units: Mapped[str] = mapped_column(String(8), server_default="metric")
    theme: Mapped[str] = mapped_column(String(8), server_default="system")
    notifications: Mapped[dict[str, bool]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    marketing_opt_in: Mapped[bool] = mapped_column(server_default=text("false"))
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AuthCode(Base):
    """One-time secret sent by e-mail: a 6-digit e-mail verification code, or a password-reset token.

    Only a SHA-256 hash is stored. A new code of the same purpose replaces the old one (unique per
    user + purpose); `attempts` caps guessing of the short verification code."""

    __tablename__ = "auth_codes"
    __table_args__ = (
        CheckConstraint("purpose IN ('verify_email', 'reset_password')", name="purpose_valid"),
        Index("ux_auth_codes_user_purpose", "user_id", "purpose", unique=True),
    )

    code_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(16))
    secret_sha256: Mapped[str] = mapped_column(String(64), index=True)
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
