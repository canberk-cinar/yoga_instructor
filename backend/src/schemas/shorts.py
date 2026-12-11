"""Shorts studio DTOs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class HighlightOut(BaseModel):
    start: int
    end: int
    score: int
    reason: Literal["energetic", "explained", "calm"]


class SourceOut(BaseModel):
    model_config = {"from_attributes": True}

    source_id: uuid.UUID
    title: str
    status: str
    size_bytes: int
    duration_s: float | None
    highlights: list[HighlightOut]
    error: str | None
    created_at: datetime
    raw_expires_at: datetime
    preview_url: str | None = None  # signed, short-lived; only while the raw video exists


class ClipIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    hook: str = Field(default="", max_length=80)
    caption: str = Field(default="", max_length=120)
    style: Literal["bold", "minimal", "none"] = "bold"
    audio: Literal["original", "muted"] = "original"
    solo: bool = False  # the trainer declares nobody else appears
    member_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _range(self) -> ClipIn:
        if not (10 <= self.end_s - self.start_s <= 60):
            raise ValueError("A clip is 10 to 60 seconds long")
        if self.solo == bool(self.member_ids):
            raise ValueError("Either only you appear (solo) or ask the members who appear")
        return self


class ConsentCounts(BaseModel):
    pending: int = 0
    approved: int = 0
    declined: int = 0


class ClipOut(BaseModel):
    model_config = {"from_attributes": True}

    clip_id: uuid.UUID
    source_id: uuid.UUID | None
    title: str
    start_s: float
    end_s: float
    hook: str
    caption: str
    style: str
    audio: str
    solo: bool
    consents_requested: int
    portfolio: bool
    status: str
    error: str | None
    created_at: datetime
    consents: ConsentCounts = ConsentCounts()
    publishable: bool = False
    video_url: str | None = None
    download_url: str | None = None  # only once publishable


class PortfolioIn(BaseModel):
    portfolio: bool


class ConsentAskIn(BaseModel):
    member_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)


class StudentOut(BaseModel):
    user_id: uuid.UUID
    name: str


class ConsentRequestOut(BaseModel):
    consent_id: uuid.UUID
    clip_id: uuid.UUID
    clip_title: str
    trainer_name: str
    status: str
    created_at: datetime
    video_url: str | None = None


class DecideIn(BaseModel):
    approve: bool


class PortfolioClipOut(BaseModel):
    clip_id: uuid.UUID
    title: str
    video_url: str
