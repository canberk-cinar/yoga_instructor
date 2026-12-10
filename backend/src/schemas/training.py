"""Program, session, today and workout DTOs."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.shared import catalog


class ExerciseOut(BaseModel):
    slug: str
    tr: str
    en: str
    pattern: str
    kind: str
    needs: list[str]
    level: int
    cues: list[str]


class ItemOut(BaseModel):
    index: int
    exercise: str
    name: str
    kind: str
    sets: int
    reps: int | None = None
    seconds: int | None = None
    minutes: int | None = None
    zone: int | None = None
    rest_s: int = 0
    loadable: bool
    suggested_load_kg: float | None = Field(None, description="From the last logged load and its RPE")
    cues: list[str]


class SessionOut(BaseModel):
    session_id: uuid.UUID
    scheduled_on: date
    day_type: str
    title: str
    minutes: int
    note: str
    done: bool
    items: list[ItemOut]


class ProgramOut(BaseModel):
    program_id: uuid.UUID
    coach: str
    title: str
    starts_on: date
    ends_on: date
    created_at: datetime
    params: dict
    sessions: list[SessionOut]


class DayOut(BaseModel):
    date: date
    day_type: str = Field(description="A training day type, or 'rest'")
    title: str
    status: Literal["done", "today", "missed", "planned", "rest"]
    session_id: uuid.UUID | None


class TodayOut(BaseModel):
    date: date
    coach: str | None
    has_program: bool
    session: SessionOut | None
    week: list[DayOut]
    week_done: int
    week_planned: int
    program_day: int = Field(description="Number of program sessions up to and including today")
    program_total: int
    streak_days: int = Field(description="Consecutive days ending today (or yesterday) with a logged workout")


class MoveIn(BaseModel):
    scheduled_on: date


class SwapIn(BaseModel):
    index: int = Field(ge=0, le=20)
    exercise: str = Field(max_length=64)


class SetIn(BaseModel):
    exercise: str = Field(max_length=64)
    set_no: int = Field(ge=1, le=20)
    reps: int | None = Field(None, ge=0, le=200)
    load_kg: float | None = Field(None, ge=0, le=500)
    seconds: int | None = Field(None, ge=0, le=7200)


class WorkoutIn(BaseModel):
    session_id: uuid.UUID | None = None
    started_at: datetime
    finished_at: datetime
    sets: list[SetIn] = Field(max_length=200)

    @model_validator(mode="after")
    def _order(self):
        if self.finished_at < self.started_at:
            raise ValueError("finished_at is before started_at")
        if (self.finished_at - self.started_at).total_seconds() > 6 * 3600:
            raise ValueError("a workout cannot last more than 6 hours")
        return self


class RecordOut(BaseModel):
    exercise: str
    name: str
    load_kg: float
    reps: int


class WorkoutOut(BaseModel):
    log_id: uuid.UUID
    session_id: uuid.UUID | None
    started_at: datetime
    finished_at: datetime
    duration_min: int
    volume_kg: float
    sets_done: int
    sets_planned: int | None
    records: list[RecordOut]
    sets: list[SetIn]
    rpe: int | None
    mood: str | None
    pain_areas: list[str]


class ReviewIn(BaseModel):
    rpe: int = Field(ge=1, le=10)
    mood: Literal["great", "ok", "tired"] | None = None
    pain_areas: list[str] = Field(default_factory=list, max_length=len(catalog.PAIN_AREAS))

    @model_validator(mode="after")
    def _pain(self):
        unknown = set(self.pain_areas) - set(catalog.PAIN_AREAS)
        if unknown:
            raise ValueError(f"unknown pain areas: {', '.join(sorted(unknown))}")
        return self


class ReviewOut(BaseModel):
    workout: WorkoutOut
    feedback: str
    adjustment: str
    pain_needs_consent: bool = Field(description="Pain areas were sent without the health consent and not stored")


class AlternativeOut(BaseModel):
    exercise: str
    name: str
    needs: list[str]
    cues: list[str]
