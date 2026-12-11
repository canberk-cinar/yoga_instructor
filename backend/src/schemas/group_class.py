from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from src.schemas.booking import GymBrief

Level = Literal["all", "beginner", "intermediate", "advanced"]


class ClassIn(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    branch: str = Field(max_length=60)
    level: Level = "all"
    description: str = Field(default="", max_length=600)
    mode: Literal["online", "in_person"]
    gym_id: uuid.UUID | None = None
    starts_at: datetime
    minutes: int = Field(ge=20, le=120)
    capacity: int = Field(ge=2, le=50)
    min_participants: int = Field(ge=1, le=50)
    price: int = Field(ge=0, le=20000)
    lesson_id: uuid.UUID | None = Field(default=None, description="A library lesson or one of the trainer's own")

    @model_validator(mode="after")
    def _min_le_capacity(self) -> ClassIn:
        if self.min_participants > self.capacity:
            raise ValueError("The minimum cannot be above the capacity")
        if self.mode == "in_person" and self.gym_id is None:
            raise ValueError("A gym is required for in-person classes")
        return self


class ClassOut(BaseModel):
    class_id: uuid.UUID
    trainer_id: uuid.UUID
    trainer_name: str
    title: str
    branch: str
    level: str
    description: str
    mode: str
    gym: GymBrief | None
    starts_at: datetime
    minutes: int
    capacity: int
    min_participants: int
    price: int
    status: str
    cancel_reason: str | None
    enrolled: int
    waitlisted: int
    my_status: Literal["enrolled", "waitlisted"] | None = None
    my_paid: bool = False
    lesson_id: uuid.UUID | None = None
    room_open: bool = False


class ParticipantOut(BaseModel):
    member_id: uuid.UUID
    name: str
    status: str
    attended: bool


class ClassDetailOut(ClassOut):
    participants: list[ParticipantOut] | None = Field(default=None, description="Only for the class's trainer")


class EnrollOut(BaseModel):
    status: Literal["enrolled", "waitlisted"]
    class_: ClassOut = Field(alias="class")

    model_config = {"populate_by_name": True}


class CancelClassIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


class AttendanceIn(BaseModel):
    present: list[uuid.UUID] = Field(max_length=50)


class RoomTokenOut(BaseModel):
    url: str
    token: str
    room: str
    identity: str
    expires_at: datetime
    title: str
    other_name: str | None = None
    note: str | None = Field(
        default=None, description="Booking note and shared program summary, for the room's Plan tab"
    )
