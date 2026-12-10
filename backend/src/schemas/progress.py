from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

MetricKind = Literal["weight", "waist", "hip", "chest", "arm", "thigh"]
Pose = Literal["front", "side", "back"]


class WeekOut(BaseModel):
    start: date
    done: int
    planned: int
    volume_kg: float
    avg_rpe: float | None
    adherence: int | None = Field(description="Percent of planned sessions done; null without a plan")
    comment: str
    goal: str


class RecordOut(BaseModel):
    exercise: str
    name: str
    load_kg: float
    reps: int
    on: date
    e1rm: float = Field(description="Estimated one-rep max (Epley)")
    previous_e1rm: float | None


class MetricIn(BaseModel):
    kind: MetricKind
    value: float = Field(gt=0, lt=400, description="kg for weight, cm for the others")
    measured_on: date


class MetricOut(BaseModel):
    model_config = {"from_attributes": True}

    metric_id: uuid.UUID
    kind: str
    value: float
    measured_on: date


class PhotoOut(BaseModel):
    model_config = {"from_attributes": True}

    photo_id: uuid.UUID
    taken_on: date
    pose: str
    width: int
    height: int
