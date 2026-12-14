from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PlanStatusOut(BaseModel):
    audience: str
    plan: str
    name: str
    paid: bool
    status: str = Field(description="free | trialing | active | canceled (canceled keeps access until access_until)")
    access_until: datetime | None
    features: list[str]
    ai_daily: int
    trial_available: bool
    store: bool = Field(default=False, description="Bought in an app store: renewed and canceled there")


class TrialIn(BaseModel):
    plan: Literal["premium", "pro"]
    period: Literal["month", "year"] = "year"


class CancelIn(BaseModel):
    audience: Literal["member", "trainer"] = "member"


class StoreEvent(BaseModel):
    """The fields of a RevenueCat webhook event that we use (others are ignored)."""

    type: str = Field(max_length=60)
    app_user_id: str = Field(default="", max_length=200)
    product_id: str = Field(default="", max_length=200)
    original_transaction_id: str | None = Field(default=None, max_length=120)
    event_timestamp_ms: int = Field(ge=0, le=4_102_444_800_000)  # until 2100
    expiration_at_ms: int | None = Field(default=None, ge=0, le=4_102_444_800_000)
    grace_period_expiration_at_ms: int | None = Field(default=None, ge=0, le=4_102_444_800_000)


class StoreWebhookIn(BaseModel):
    event: StoreEvent
