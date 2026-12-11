"""Profile DTOs, validated against the shared catalog (src/shared/catalog.py)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.schemas.admin_panel import AdminStatusOut
from src.schemas.auth import UserOut
from src.schemas.billing import PlanStatusOut
from src.schemas.common import FromOrm
from src.schemas.trainer import TrainerStatusOut
from src.shared import catalog
from src.shared.coaches import COACHES


def _only(values: list[str], allowed, what: str) -> list[str]:
    unknown = [v for v in values if v not in allowed]
    if unknown:
        raise ValueError(f"unknown {what}: {', '.join(unknown)}")
    return list(dict.fromkeys(values))  # de-duplicated, order kept


class ProfileOut(FromOrm):
    signup_intent: str
    goals: list[str]
    level: str | None
    days_per_week: int | None
    session_minutes: int | None
    pain_areas: list[str] = Field(description="Health data: only with the health_data consent")
    sports: list[str]
    place: str | None
    equipment: dict[str, str | None]
    coach: str | None
    city: str | None
    phone: str | None
    locale: str
    units: str
    theme: str
    notifications: dict[str, bool]
    marketing_opt_in: bool
    onboarding_completed_at: datetime | None


class ProfileUpdateIn(BaseModel):
    """Partial update: only the fields sent are changed."""

    display_name: str | None = Field(None, min_length=2, max_length=80)
    goals: list[str] | None = Field(None, max_length=len(catalog.GOALS))
    level: str | None = None
    days_per_week: int | None = Field(None, ge=catalog.DAYS_PER_WEEK[0], le=catalog.DAYS_PER_WEEK[1])
    session_minutes: int | None = Field(None, ge=catalog.SESSION_MINUTES[0], le=catalog.SESSION_MINUTES[1])
    pain_areas: list[str] | None = Field(None, max_length=len(catalog.PAIN_AREAS))
    sports: list[str] | None = Field(None, max_length=len(catalog.SPORTS))
    place: str | None = None
    equipment: dict[str, str | None] | None = Field(None, max_length=len(catalog.EQUIPMENT))
    coach: str | None = None
    city: str | None = Field(None, max_length=80)
    phone: str | None = Field(None, pattern=r"^\+?[0-9 ()-]{7,32}$")
    locale: Literal["tr", "en"] | None = None
    units: Literal["metric", "imperial"] | None = None
    theme: Literal["system", "light", "dark"] | None = None
    notifications: dict[str, bool] | None = None
    marketing_opt_in: bool | None = None

    @field_validator("goals")
    @classmethod
    def _goals(cls, v):
        if v is None:
            return None
        goals = _only(v, catalog.GOALS, "goals")
        if len(goals) > catalog.MAX_GOALS:
            raise ValueError(f"at most {catalog.MAX_GOALS} goals")
        return goals

    @field_validator("pain_areas")
    @classmethod
    def _pain(cls, v):
        return None if v is None else _only(v, catalog.PAIN_AREAS, "pain areas")

    @field_validator("sports")
    @classmethod
    def _sports(cls, v):
        return None if v is None else _only(v, catalog.SPORTS, "sports")

    @field_validator("level")
    @classmethod
    def _level(cls, v):
        if v is not None and v not in catalog.LEVELS:
            raise ValueError("unknown level")
        return v

    @field_validator("place")
    @classmethod
    def _place(cls, v):
        if v is not None and v not in catalog.PLACES:
            raise ValueError("unknown place")
        return v

    @field_validator("coach")
    @classmethod
    def _coach(cls, v):
        if v is not None and v not in COACHES:
            raise ValueError("unknown coach")
        return v

    @field_validator("equipment")
    @classmethod
    def _equipment(cls, v):
        if v is None:
            return None
        for item, detail in v.items():
            spec = catalog.EQUIPMENT.get(item)
            if spec is None:
                raise ValueError(f"unknown equipment: {item}")
            if detail is not None and detail not in (spec["details"] or []):
                raise ValueError(f"unknown detail for {item}: {detail}")
        return v

    @field_validator("notifications")
    @classmethod
    def _notifications(cls, v):
        if v is None:
            return None
        valid = {f"{t}|{c}" for t in catalog.NOTIFICATION_TOPICS for c in catalog.NOTIFICATION_CHANNELS}
        unknown = set(v) - valid
        if unknown:
            raise ValueError(f"unknown notification switches: {', '.join(sorted(unknown))}")
        return v

    @model_validator(mode="after")
    def _something(self):
        if not self.model_fields_set:
            raise ValueError("send at least one field")
        return self


class MeOut(BaseModel):
    """Everything the client needs after sign-in to decide where to go (verify, onboarding, app)."""

    user: UserOut
    profile: ProfileOut
    health_processing_allowed: bool
    plan: PlanStatusOut
    trainer: TrainerStatusOut
    admin: AdminStatusOut | None = None
