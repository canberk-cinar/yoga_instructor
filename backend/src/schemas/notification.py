from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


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


class UnreadOut(BaseModel):
    unread: int
