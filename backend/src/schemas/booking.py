from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Mode = Literal["online", "in_person"]


class GymOut(BaseModel):
    model_config = {"from_attributes": True}

    gym_id: uuid.UUID
    name: str
    kind: str
    address: str | None
    district: str | None
    city: str | None
    lat: float
    lon: float
    tags: dict[str, str]
    trainers: int = 0


class GymDetailOut(GymOut):
    trainer_ids: list[uuid.UUID] = []
    attribution: str = "© OpenStreetMap katkıcıları (ODbL)"


class GymBrief(BaseModel):
    gym_id: uuid.UUID
    name: str
    district: str | None


class TrainerGymsIn(BaseModel):
    gym_ids: list[uuid.UUID] = Field(max_length=10)


class WeeklySlot(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    minute: int = Field(ge=0, le=1439, description="Minutes after midnight, Istanbul time")

    @field_validator("minute")
    @classmethod
    def _quarter(cls, v: int) -> int:
        if v % 15:
            raise ValueError("Lessons start on the quarter hour")
        return v


class AvailabilityIn(BaseModel):
    slots: list[WeeklySlot] = Field(max_length=7 * 24)


class AvailabilityOut(BaseModel):
    slots: list[WeeklySlot]


class SlotOut(BaseModel):
    starts_at: datetime
    taken: bool


class SlotsOut(BaseModel):
    modes: dict[str, int] = Field(description="Offered lesson modes and their prices (TRY)")
    minutes: int
    slots: list[SlotOut]
    gyms: list[GymBrief]


class BookingIn(BaseModel):
    trainer_id: uuid.UUID
    starts_at: datetime
    mode: Mode
    gym_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=400)
    share_program: bool = False
    accept_policy: Literal[True]


class BookingOut(BaseModel):
    booking_id: uuid.UUID
    role: Literal["member", "trainer"]
    other_id: uuid.UUID
    other_name: str
    mode: str
    gym: GymBrief | None
    starts_at: datetime
    minutes: int
    price: int
    status: str
    note: str | None
    shared_summary: str | None
    canceled_by: str | None
    free_cancel: bool
    ended: bool
    can_review: bool
    paid: bool = False


class CancelOut(BaseModel):
    booking: BookingOut
    late: bool = Field(description="Canceled by the member less than 24 hours before the start")
    refunded: int = Field(default=0, description="Refund queued for this cancellation, in kuruş")


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=600)


class ReviewOut(BaseModel):
    review_id: uuid.UUID
    rating: int
    comment: str | None
    author: str
    created_at: datetime


class ReviewsOut(BaseModel):
    average: float | None
    count: int
    lessons: int
    items: list[ReviewOut]
