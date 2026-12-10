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


class TrialIn(BaseModel):
    plan: Literal["premium", "pro"]
    period: Literal["month", "year"] = "year"


class CancelIn(BaseModel):
    audience: Literal["member", "trainer"] = "member"
