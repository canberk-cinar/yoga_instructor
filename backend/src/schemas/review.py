from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.schemas.common import FromOrm

Decision = Literal["approve", "reject", "request_changes"]


class DecisionIn(BaseModel):
    decision: Decision
    note: str | None = Field(default=None, max_length=2000)


class RuleDecisionIn(DecisionIn):
    """Edits a reviewer makes together with the decision; omitted fields stay as they are."""

    action: Literal["refer", "exclude", "modify", "caution"] | None = None
    warning_key: str | None = Field(default=None, max_length=128)
    modification_term_id: str | None = Field(default=None, max_length=128)


class WarningCreateIn(BaseModel):
    warning_key: str = Field(pattern=r"^[a-z0-9_]+(\.[a-z0-9_]+)*$", max_length=128)
    text_tr: str = Field(min_length=10, max_length=2000)
    text_en_source: str | None = Field(default=None, max_length=4000)
    source_chunk_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)


class WarningEditIn(BaseModel):
    text_tr: str = Field(min_length=10, max_length=2000)
    note: str | None = Field(default=None, max_length=2000)


class QueueItemOut(BaseModel):
    target_type: str
    target_id: str
    review_status: str
    summary: dict[str, Any]


class DecisionOut(FromOrm):
    decision_id: uuid.UUID
    target_type: str
    target_id: str
    decision: str
    reviewer_id: uuid.UUID | None
    reviewer_expertise: str
    note: str | None
    changes: dict[str, Any]
    created_at: datetime


class ReviewResultOut(BaseModel):
    target_type: str
    target_id: str
    review_status: str
    engine_reloaded: bool


class UserAccessIn(BaseModel):
    role: Literal["member", "reviewer"]
    expertise: Literal["yoga_teacher", "health_professional"] | None = None
    is_active: bool = True


class AdminUserOut(FromOrm):
    user_id: uuid.UUID
    email: str
    role: str
    expertise: str | None
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
