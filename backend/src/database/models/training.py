"""Training programs, their sessions, and the workouts the user logs."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base


class Program(Base):
    """A 4-week block written by the generator from the profile. One active program per user."""

    __tablename__ = "programs"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="status_valid"),
        Index("ux_programs_one_active", "user_id", unique=True, postgresql_where=text("status = 'active'")),
    )

    program_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    coach: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(120))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), server_default="active")
    params: Mapped[dict] = mapped_column(JSONB)  # profile snapshot the program was written from
    generator_version: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProgramSession(Base):
    """One training day. `items` = [{exercise, sets, reps|seconds|minutes, zone?, rest_s}]."""

    __tablename__ = "program_sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    program_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("programs.program_id", ondelete="CASCADE"), index=True
    )
    scheduled_on: Mapped[date] = mapped_column(Date, index=True)
    day_type: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(80))
    minutes: Mapped[int] = mapped_column(SmallInteger)
    note: Mapped[str] = mapped_column(Text)
    items: Mapped[list[dict]] = mapped_column(JSONB)


class WorkoutLog(Base):
    """A finished workout. `sets` = [{exercise, set_no, reps?, load_kg?, seconds?}].

    `pain_areas` is health data: only stored with an active health_data consent."""

    __tablename__ = "workout_logs"
    __table_args__ = (
        CheckConstraint("rpe IS NULL OR rpe BETWEEN 1 AND 10", name="rpe_range"),
        CheckConstraint("mood IS NULL OR mood IN ('great', 'ok', 'tired')", name="mood_valid"),
    )

    log_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("program_sessions.session_id", ondelete="SET NULL"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    sets: Mapped[list[dict]] = mapped_column(JSONB)
    rpe: Mapped[int | None] = mapped_column(SmallInteger)
    mood: Mapped[str | None] = mapped_column(String(8))
    pain_areas: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
