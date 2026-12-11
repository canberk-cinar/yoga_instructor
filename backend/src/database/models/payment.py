"""Payments (W8a): one order per checkout, refunds against it. Amounts are in kuruş (1 TRY = 100).

Card data never reaches us: the provider hosts the card form; we keep only its references."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

ORDER_PURPOSES = ("premium", "booking", "class")
ORDER_STATUSES = ("pending", "paid", "failed", "refunded", "partially_refunded")


class PaymentOrder(Base):
    __tablename__ = "payment_orders"
    __table_args__ = (
        CheckConstraint(f"purpose IN {ORDER_PURPOSES}", name="purpose_valid"),
        CheckConstraint(f"status IN {ORDER_STATUSES}", name="status_valid"),
        CheckConstraint("amount > 0 AND refunded_amount >= 0 AND refunded_amount <= amount", name="amounts_valid"),
        Index("ix_payment_orders_user", "user_id", "created_at"),
        Index("ix_payment_orders_ref", "purpose", "ref_id"),
        Index("ux_payment_orders_token", "provider_token", unique=True),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(10))
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # booking / class; None for premium
    description: Mapped[str] = mapped_column(String(120))
    amount: Mapped[int] = mapped_column(Integer)  # kuruş
    currency: Mapped[str] = mapped_column(String(3), server_default="TRY")
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    provider: Mapped[str] = mapped_column(String(10))
    provider_token: Mapped[str] = mapped_column(String(120))
    provider_payment_id: Mapped[str | None] = mapped_column(String(64))
    provider_item_id: Mapped[str | None] = mapped_column(String(64))  # the transaction refunds go against
    refunded_amount: Mapped[int] = mapped_column(Integer, server_default="0")
    meta: Mapped[dict] = mapped_column(JSONB, server_default="{}")  # e.g. {"plan": "premium", "period": "year"}
    failure: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PaymentRefund(Base):
    __tablename__ = "payment_refunds"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("status IN ('pending', 'done', 'failed')", name="status_valid"),
        Index("ix_payment_refunds_pending", "status", postgresql_where="status = 'pending'"),
    )

    refund_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_orders.order_id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(80))
    # pending → done; a refund the provider refuses stays pending and is retried by housekeeping,
    # then marked failed after MAX_ATTEMPTS (needs a person: support / admin).
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(200))
    provider_ref: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
