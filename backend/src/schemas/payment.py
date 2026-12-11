from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class PremiumCheckoutIn(BaseModel):
    period: Literal["month", "year"]


class CheckoutOut(BaseModel):
    order_id: uuid.UUID
    page_url: str
    amount: int  # kuruş


class RefundOut(BaseModel):
    amount: int
    reason: str
    status: str
    created_at: datetime


class OrderOut(BaseModel):
    order_id: uuid.UUID
    purpose: str
    description: str
    amount: int  # kuruş
    currency: str
    status: str
    refunded_amount: int
    failure: str | None
    created_at: datetime
    paid_at: datetime | None
    refunds: list[RefundOut] = []
    return_to: str


class FakeCompleteIn(BaseModel):
    success: bool
