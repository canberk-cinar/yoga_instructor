"""Trainers (W6a): applications with encrypted documents, the public profile an approval creates.

A user becomes a trainer by an approved application; `users.role` is unchanged (a trainer is still a
member and switches modes in the app)."""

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
    LargeBinary,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

APPLICATION_STATUSES = ("pending", "approved", "rejected")
DOCUMENT_KINDS = ("id_front", "id_back", "certificate")
TEACHING_PLACES = ("online", "in_person", "both")


class TrainerApplication(Base):
    __tablename__ = "trainer_applications"
    __table_args__ = (
        CheckConstraint(f"status IN {APPLICATION_STATUSES}", name="status_valid"),
        CheckConstraint(f"place IN {TEACHING_PLACES}", name="place_valid"),
        CheckConstraint("experience_years BETWEEN 0 AND 60", name="years_range"),
        # at most one application under review per user
        Index("ux_trainer_applications_pending", "user_id", unique=True, postgresql_where=text("status = 'pending'")),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    legal_name: Mapped[str] = mapped_column(String(120))
    # Encrypted (services/crypto.py); set to NULL with the ID images after the retention period.
    national_id_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    branches: Mapped[list[str]] = mapped_column(JSONB)  # catalog slugs, "branch" or "branch:variant"
    experience_years: Mapped[int] = mapped_column(Integer)
    bio: Mapped[str] = mapped_column(String(400))
    place: Mapped[str] = mapped_column(String(10))
    city: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    decision_reason: Mapped[str | None] = mapped_column(String(400))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    id_purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainerDocument(Base):
    """An uploaded file, encrypted in private storage. Uploaded before the application is sent, so
    `application_id` is NULL until then (housekeeping drops unattached drafts after a day)."""

    __tablename__ = "trainer_documents"
    __table_args__ = (CheckConstraint(f"kind IN {DOCUMENT_KINDS}", name="kind_valid"),)

    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    application_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trainer_applications.application_id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(120))  # certificate name, or the original file name
    content_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(String(200))
    verified: Mapped[bool] = mapped_column(Boolean, server_default="false")  # certificates, on approval
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainerProfile(Base):
    """The portfolio. Created by an approved application; visible to members once `published`."""

    __tablename__ = "trainer_profiles"
    __table_args__ = (
        CheckConstraint(f"place IN {TEACHING_PLACES}", name="place_valid"),
        CheckConstraint("experience_years BETWEEN 0 AND 60", name="years_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    display_name: Mapped[str] = mapped_column(String(80))
    headline: Mapped[str] = mapped_column(String(120), server_default="")
    bio: Mapped[str] = mapped_column(String(1200), server_default="")
    branches: Mapped[list[str]] = mapped_column(JSONB)
    experience_years: Mapped[int] = mapped_column(Integer)
    place: Mapped[str] = mapped_column(String(10))
    city: Mapped[str | None] = mapped_column(String(60))
    photo_key: Mapped[str | None] = mapped_column(String(200))
    published: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Lesson prices in whole TRY (W6b); None = that kind of lesson is not offered
    price_online: Mapped[int | None] = mapped_column(Integer)
    price_in_person: Mapped[int | None] = mapped_column(Integer)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
