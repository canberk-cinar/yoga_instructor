"""Subscriptions. Until a payment provider exists (W8), the only way in is a free trial."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base


class Subscription(Base):
    """One row per started plan. Status: trialing | active | canceled. Whether access continues is
    decided by the dates (`access_until`), so nothing has to flip a flag when a trial ends."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("audience IN ('member', 'trainer')", name="audience_valid"),
        CheckConstraint("status IN ('trialing', 'active', 'canceled')", name="status_valid"),
        CheckConstraint("period IN ('month', 'year')", name="period_valid"),
        Index("ix_subscriptions_user_audience", "user_id", "audience", "created_at"),
    )

    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    audience: Mapped[str] = mapped_column(String(8))
    plan: Mapped[str] = mapped_column(String(16))
    period: Mapped[str] = mapped_column(String(6))
    status: Mapped[str] = mapped_column(String(10))
    access_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str] = mapped_column(String(16), server_default="none")  # none = trial without payment
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
