"""Trainer payouts (W8b): the payout account (sub-merchant at the provider) and the earnings ledger.

Lesson and class payments are split at checkout: the trainer's share is held by the provider and
released ("item approval") once the lesson took place. Amounts in kuruş."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, LargeBinary, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

ACCOUNT_KINDS = ("personal", "private_company", "limited_company")
EARNING_STATUSES = ("pending", "released", "reversed", "partially_reversed")


class PayoutAccount(Base):
    """One per trainer. IBAN and identity number are encrypted (services/crypto.py); only the last four
    IBAN digits are kept in clear for display."""

    __tablename__ = "payout_accounts"
    __table_args__ = (CheckConstraint(f"kind IN {ACCOUNT_KINDS}", name="kind_valid"),)

    trainer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trainer_profiles.user_id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    legal_name: Mapped[str] = mapped_column(String(160))  # person or company title
    iban_enc: Mapped[bytes] = mapped_column(LargeBinary)
    iban_last4: Mapped[str] = mapped_column(String(4))
    identity_enc: Mapped[bytes | None] = mapped_column(LargeBinary)  # T.C. kimlik no (personal / private company)
    tax_office: Mapped[str | None] = mapped_column(String(80))
    tax_number: Mapped[str | None] = mapped_column(String(11))  # companies
    address: Mapped[str] = mapped_column(String(240))
    city: Mapped[str] = mapped_column(String(60))
    provider: Mapped[str] = mapped_column(String(10))
    provider_key: Mapped[str] = mapped_column(String(80))  # sub-merchant key
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Earning(Base):
    """The trainer's share of one paid lesson or class seat."""

    __tablename__ = "trainer_earnings"
    __table_args__ = (
        CheckConstraint(f"status IN {EARNING_STATUSES}", name="status_valid"),
        CheckConstraint("gross > 0 AND net >= 0 AND commission >= 0 AND reversed >= 0", name="amounts_valid"),
        Index("ix_trainer_earnings_trainer", "trainer_id", "created_at"),
        Index("ux_trainer_earnings_order", "order_id", unique=True),
    )

    earning_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trainer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("payment_orders.order_id", ondelete="CASCADE")
    )
    purpose: Mapped[str] = mapped_column(String(10))  # booking | class
    ref_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    lesson_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lesson_minutes: Mapped[int] = mapped_column(SmallInteger)
    gross: Mapped[int] = mapped_column(Integer)
    commission_pct: Mapped[int] = mapped_column(SmallInteger)
    commission: Mapped[int] = mapped_column(Integer)
    net: Mapped[int] = mapped_column(Integer)
    reversed: Mapped[int] = mapped_column(Integer, server_default="0")  # net taken back by refunds
    status: Mapped[str] = mapped_column(String(20), server_default="pending")
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
