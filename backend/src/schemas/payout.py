from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PayoutAccountIn(BaseModel):
    kind: Literal["personal", "private_company", "limited_company"]
    legal_name: str = Field(min_length=3, max_length=160, description="Full name, or the company title")
    iban: str = Field(min_length=26, max_length=34)
    identity_number: str | None = Field(
        default=None, max_length=11, description="T.C. kimlik no (personal, sole proprietor)"
    )
    tax_office: str | None = Field(default=None, max_length=80)
    tax_number: str | None = Field(default=None, max_length=10, description="Vergi no (limited / joint-stock)")
    address: str = Field(min_length=5, max_length=240)
    city: str = Field(min_length=2, max_length=60)
    accept_terms: Literal[True]


class PayoutAccountOut(BaseModel):
    kind: str
    legal_name: str
    iban_masked: str
    tax_office: str | None
    address: str
    city: str
    commission_pct: int
    updated_at: datetime


class EarningOut(BaseModel):
    earning_id: uuid.UUID
    purpose: str
    lesson_at: datetime
    gross: int
    commission_pct: int
    commission: int
    net: int
    reversed: int
    status: str
    released_at: datetime | None


class EarningsOut(BaseModel):
    account: PayoutAccountOut | None
    commission_pct: int
    pending: int = Field(description="Net held until lessons take place (kuruş)")
    released: int = Field(description="Net released to the payout account (kuruş)")
    month_net: int = Field(description="Released + pending net of lessons in the current month (kuruş)")
    items: list[EarningOut]
