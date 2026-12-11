"""Lesson plans (W9a): the ready-made library (owner NULL) and trainers' own lessons, plus the
stick-figure animations trainers save into them."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

LESSON_STATUSES = ("draft", "approved", "private")
LESSON_LEVELS = ("beginner", "intermediate", "advanced", "all")


class LessonPlan(Base):
    __tablename__ = "lesson_plans"
    __table_args__ = (
        CheckConstraint(f"status IN {LESSON_STATUSES}", name="status_valid"),
        CheckConstraint(f"level IN {LESSON_LEVELS}", name="level_valid"),
        CheckConstraint("minutes BETWEEN 10 AND 180", name="minutes_range"),
        CheckConstraint("(owner_id IS NULL) = (library_key IS NOT NULL)", name="library_or_owned"),
        Index("ux_lesson_plans_library_key", "library_key", unique=True),
        Index("ix_lesson_plans_branch", "branch", "level"),
        Index("ix_lesson_plans_owner", "owner_id", "updated_at"),
    )

    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE")
    )
    library_key: Mapped[str | None] = mapped_column(String(80))  # library lessons: branch:variant:level:minutes
    based_on: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_plans.lesson_id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(10))
    branch: Mapped[str] = mapped_column(String(30))
    variant: Mapped[str | None] = mapped_column(String(30))
    level: Mapped[str] = mapped_column(String(14))
    minutes: Mapped[int] = mapped_column(SmallInteger)
    place: Mapped[str] = mapped_column(String(10))  # online | in_person | both
    title: Mapped[str] = mapped_column(String(120))
    blurb: Mapped[str] = mapped_column(String(400), server_default="")
    blocks: Mapped[list] = mapped_column(JSONB)  # [{name, minutes, moves: [{name, dose}]}]
    notice: Mapped[bool] = mapped_column(Boolean, server_default="false")  # general content, not medical advice
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SavedAnimation(Base):
    """A stick-figure animation set up in the studio (the figure itself is drawn by the app)."""

    __tablename__ = "trainer_animations"
    __table_args__ = (
        CheckConstraint("speed IN ('slow', 'normal', 'fast')", name="speed_valid"),
        CheckConstraint("style IN ('line', 'color', 'outline')", name="style_valid"),
        Index("ix_trainer_animations_owner", "trainer_id", "created_at"),
    )

    animation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trainer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    move: Mapped[str] = mapped_column(String(30))  # key in the app's pose catalog
    title: Mapped[str] = mapped_column(String(80))
    speed: Mapped[str] = mapped_column(String(8), server_default="normal")
    style: Mapped[str] = mapped_column(String(8), server_default="line")
    mirror: Mapped[bool] = mapped_column(Boolean, server_default="false")
    narration: Mapped[bool] = mapped_column(Boolean, server_default="true")
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_plans.lesson_id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
