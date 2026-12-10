"""Body measurements and progress photos. Both are health data: written only with an active
health_data consent and erased when it is withdrawn (db_services/consent.py)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

METRIC_KINDS = ("weight", "waist", "hip", "chest", "arm", "thigh")
PHOTO_POSES = ("front", "side", "back")


class BodyMetric(Base):
    """One measurement: weight in kg, the others in cm."""

    __tablename__ = "body_metrics"
    __table_args__ = (
        CheckConstraint(f"kind IN {METRIC_KINDS}", name="kind_valid"),
        CheckConstraint("value > 0 AND value < 400", name="value_range"),
        Index("ix_body_metrics_user_kind_day", "user_id", "kind", "measured_on"),
    )

    metric_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))
    value: Mapped[float] = mapped_column(Numeric(5, 1, asdecimal=False))
    measured_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProgressPhoto(Base):
    """A progress photo. The image lives in private storage under `storage_key` (re-encoded JPEG,
    metadata stripped); it is only ever served to its owner."""

    __tablename__ = "progress_photos"
    __table_args__ = (CheckConstraint(f"pose IN {PHOTO_POSES}", name="pose_valid"),)

    photo_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    taken_on: Mapped[date] = mapped_column(Date)
    pose: Mapped[str] = mapped_column(String(8))
    storage_key: Mapped[str] = mapped_column(String(160), unique=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
