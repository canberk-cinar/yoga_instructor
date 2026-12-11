from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

RoleId = Literal["super", "support", "content", "finance", "hr"]


class AdminStatusOut(BaseModel):
    role: str
    perms: list[str]


class FeatureChange(BaseModel):
    plan: str = Field(max_length=16)
    feature: str = Field(max_length=32)
    enabled: bool


class FeaturesIn(BaseModel):
    changes: list[FeatureChange] = Field(min_length=1, max_length=50)


class UserRowOut(BaseModel):
    user_id: uuid.UUID
    email: str
    name: str
    kind: Literal["member", "trainer", "admin"]
    plan: str
    is_active: bool
    created_at: datetime


class UserDetailOut(UserRowOut):
    member_plan: str
    trainer_plan: str | None
    trainer_published: bool | None
    features: list[str] = Field(description="Effective member features (plan + overrides)")
    overrides: dict[str, bool]
    admin_role: str | None


class SuspendIn(BaseModel):
    active: bool
    reason: str | None = Field(default=None, max_length=200)


class PlanIn(BaseModel):
    audience: Literal["member", "trainer"]
    plan: Literal["free", "premium", "standard", "pro"]
    days: int = Field(default=30, ge=0, le=730)


class OverrideIn(BaseModel):
    feature: str = Field(max_length=32)
    enabled: bool | None = Field(description="True grants, False revokes, null follows the plan")


class RolePermsIn(BaseModel):
    perms: list[str] = Field(max_length=40)


class AdminRowOut(BaseModel):
    user_id: uuid.UUID
    email: str
    name: str
    role: str
    is_active: bool
    last_login_at: datetime | None


class InviteIn(BaseModel):
    email: EmailStr
    role: RoleId


class AdminRoleIn(BaseModel):
    role: RoleId | None = Field(description="null removes the admin role")


class AuditOut(BaseModel):
    action: str
    target: str | None
    detail: dict[str, Any]
    admin: str | None
    created_at: datetime


class OverviewOut(BaseModel):
    members: int
    new_members: int
    trainers: int
    pending_applications: int
    lessons_week: int
    class_fill_pct: int | None
    premium: int
    usage: dict[str, int]
