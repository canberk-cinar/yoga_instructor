from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["beginner", "intermediate", "advanced", "all"]
Place = Literal["online", "in_person", "both"]


class MoveIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    dose: str = Field(default="", max_length=40)


class BlockIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    minutes: int = Field(ge=1, le=120)
    moves: list[MoveIn] = Field(max_length=20)


class LessonOut(BaseModel):
    model_config = {"from_attributes": True}

    lesson_id: uuid.UUID
    status: str
    owned: bool = False
    library: bool = False
    branch: str
    variant: str | None
    level: str
    minutes: int
    place: str
    title: str
    blurb: str
    blocks: list[dict]
    notice: bool
    based_on: uuid.UUID | None
    updated_at: datetime


class LibraryOut(BaseModel):
    total: int
    counts: dict[str, int]
    items: list[LessonOut]


class LessonIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    branch: str = Field(max_length=30)
    variant: str | None = Field(default=None, max_length=30)
    level: Level = "all"
    minutes: int = Field(ge=10, le=180)
    place: Place = "both"
    blurb: str = Field(default="", max_length=400)
    blocks: list[BlockIn] = Field(min_length=1, max_length=10)


class LessonPatch(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    level: Level | None = None
    minutes: int | None = Field(default=None, ge=10, le=180)
    place: Place | None = None
    blurb: str | None = Field(default=None, max_length=400)
    blocks: list[BlockIn] | None = Field(default=None, min_length=1, max_length=10)


class ReviewIn(BaseModel):
    approved: bool


class AssistantIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class AssistantOut(BaseModel):
    text: str
    intent: str
    coverage: dict[str, int] = Field(description="Movement area label → % of the trainer's lessons touching it")
    suggestions: list[dict[str, str]]
    chips: list[str]
    plan: LessonOut | None = Field(default=None, description="A drafted (unsaved) plan for the 'plan' intent")
    lessons_seen: int


class AnimationIn(BaseModel):
    move: str = Field(min_length=2, max_length=30)
    title: str = Field(min_length=2, max_length=80)
    speed: Literal["slow", "normal", "fast"] = "normal"
    style: Literal["line", "color", "outline"] = "line"
    mirror: bool = False
    narration: bool = True
    lesson_id: uuid.UUID | None = None


class AnimationOut(AnimationIn):
    model_config = {"from_attributes": True}

    animation_id: uuid.UUID
    created_at: datetime
