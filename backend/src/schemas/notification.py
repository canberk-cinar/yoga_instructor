from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class NotificationOut(BaseModel):
    model_config = {"from_attributes": True}

    notification_id: uuid.UUID
    type: str
    title: str
    body: str
    link: str | None
    action: str | None
    read_at: datetime | None
    created_at: datetime


class DeviceIn(BaseModel):
    token: str = Field(max_length=200, pattern=r"^(ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_\-:]+\]$")
    platform: Literal["ios", "android"]


class DeviceRemoveIn(BaseModel):
    token: str = Field(max_length=200)


class UnreadOut(BaseModel):
    unread: int
