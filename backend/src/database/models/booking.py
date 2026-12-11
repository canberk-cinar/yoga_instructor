"""Gyms (OpenStreetMap import), where trainers teach, weekly availability, bookings and reviews (W6b).

Gym data comes from OpenStreetMap (ODbL): keep the attribution wherever it is shown."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

BOOKING_STATUSES = ("requested", "confirmed", "declined", "canceled", "completed")
LESSON_MODES = ("online", "in_person")


class Gym(Base):
    __tablename__ = "gyms"
    __table_args__ = (
        UniqueConstraint("osm_type", "osm_id", name="uq_gyms_osm"),
        CheckConstraint("lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180", name="coords_valid"),
        Index("ix_gyms_lat_lon", "lat", "lon"),
        Index("ix_gyms_city", "city"),
    )

    gym_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    osm_type: Mapped[str | None] = mapped_column(String(8))  # node | way | relation
    osm_id: Mapped[int | None] = mapped_column(BigInteger)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(40))  # fitness_centre, sports_centre, yoga …
    address: Mapped[str | None] = mapped_column(String(240))
    district: Mapped[str | None] = mapped_column(String(80))
    city: Mapped[str | None] = mapped_column(String(80))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    tags: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # opening_hours, website, phone, sport …
    source: Mapped[str] = mapped_column(String(8), server_default="osm")
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")  # false: gone from OSM
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrainerGym(Base):
    """Where a trainer teaches in person."""

    __tablename__ = "trainer_gyms"

    trainer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trainer_profiles.user_id", ondelete="CASCADE"), primary_key=True
    )
    gym_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("gyms.gym_id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Availability(Base):
    """A weekly recurring lesson start (Europe/Istanbul wall time)."""

    __tablename__ = "trainer_availability"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("minute_of_day BETWEEN 0 AND 1439", name="minute_range"),
    )

    trainer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trainer_profiles.user_id", ondelete="CASCADE"), primary_key=True
    )
    weekday: Mapped[int] = mapped_column(SmallInteger, primary_key=True)  # 0 = Monday
    minute_of_day: Mapped[int] = mapped_column(SmallInteger, primary_key=True)


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(f"status IN {BOOKING_STATUSES}", name="status_valid"),
        CheckConstraint(f"mode IN {LESSON_MODES}", name="mode_valid"),
        CheckConstraint("member_id <> trainer_id", name="not_self"),
        CheckConstraint("mode = 'online' OR gym_id IS NOT NULL", name="in_person_has_gym"),
        # one live booking per trainer and start time: concurrent requests cannot double-book
        Index(
            "ux_bookings_trainer_slot",
            "trainer_id",
            "starts_at",
            unique=True,
            postgresql_where=text("status IN ('requested', 'confirmed')"),
        ),
        Index("ix_bookings_member", "member_id", "starts_at"),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    trainer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    mode: Mapped[str] = mapped_column(String(10))
    gym_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("gyms.gym_id", ondelete="SET NULL"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    minutes: Mapped[int] = mapped_column(SmallInteger)
    price: Mapped[int] = mapped_column(Integer)  # TRY, shown; paid outside the app until W8
    status: Mapped[str] = mapped_column(String(10), server_default="requested")
    note: Mapped[str | None] = mapped_column(String(400))
    shared_summary: Mapped[str | None] = mapped_column(String(400))  # program summary the member chose to share
    canceled_by: Mapped[str | None] = mapped_column(String(8))  # member | trainer
    paid: Mapped[bool] = mapped_column(Boolean, server_default="false")  # W8a: set by a paid order
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Review(Base):
    """One review per completed booking, by its member."""

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        Index("ix_reviews_trainer_created", "trainer_id", "created_at"),
    )

    review_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bookings.booking_id", ondelete="CASCADE"), unique=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    trainer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(String(600))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
