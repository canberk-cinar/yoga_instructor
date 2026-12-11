"""Group classes (W7): a trainer's scheduled class with capacity, a minimum to run, and a waitlist."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

CLASS_STATUSES = ("scheduled", "canceled", "done")
ENROLLMENT_STATUSES = ("enrolled", "waitlisted", "left")
LEVELS = ("all", "beginner", "intermediate", "advanced")


class GroupClass(Base):
    __tablename__ = "group_classes"
    __table_args__ = (
        CheckConstraint(f"status IN {CLASS_STATUSES}", name="status_valid"),
        CheckConstraint(f"level IN {LEVELS}", name="level_valid"),
        CheckConstraint("mode IN ('online', 'in_person')", name="mode_valid"),
        CheckConstraint("mode = 'online' OR gym_id IS NOT NULL", name="in_person_has_gym"),
        CheckConstraint("capacity BETWEEN 2 AND 50", name="capacity_range"),
        CheckConstraint("min_participants BETWEEN 1 AND capacity", name="min_range"),
        CheckConstraint("minutes BETWEEN 20 AND 120", name="minutes_range"),
        Index("ix_group_classes_starts", "status", "starts_at"),
        Index("ix_group_classes_trainer", "trainer_id", "starts_at"),
    )

    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trainer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trainer_profiles.user_id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(80))
    branch: Mapped[str] = mapped_column(String(60))  # catalog slug ("yoga" or "yoga:vinyasa")
    level: Mapped[str] = mapped_column(String(14), server_default="all")
    description: Mapped[str] = mapped_column(String(600), server_default="")
    mode: Mapped[str] = mapped_column(String(10))
    gym_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("gyms.gym_id", ondelete="SET NULL"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    minutes: Mapped[int] = mapped_column(SmallInteger)
    capacity: Mapped[int] = mapped_column(SmallInteger)
    min_participants: Mapped[int] = mapped_column(SmallInteger)
    price: Mapped[int] = mapped_column(Integer)  # TRY per person, paid to the trainer until W8
    status: Mapped[str] = mapped_column(String(10), server_default="scheduled")
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    # W9a: the lesson plan the class follows (shown in the room's Plan tab)
    lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lesson_plans.lesson_id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Enrollment(Base):
    __tablename__ = "class_enrollments"
    __table_args__ = (
        UniqueConstraint("class_id", "member_id", name="uq_enrollment"),
        CheckConstraint(f"status IN {ENROLLMENT_STATUSES}", name="status_valid"),
        Index("ix_enrollments_member", "member_id"),
    )

    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("group_classes.class_id", ondelete="CASCADE")
    )
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10))
    attended: Mapped[bool] = mapped_column(Boolean, server_default="false")
    paid: Mapped[bool] = mapped_column(Boolean, server_default="false")  # W8a; free classes count as paid
    # ordering for the waitlist (first come, first served); refreshed on every join
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
