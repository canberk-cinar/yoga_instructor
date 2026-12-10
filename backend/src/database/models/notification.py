"""In-app notifications (the bell). Texts never carry health details: they may later be pushed to a
lock screen."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base

NOTIFICATION_TYPES = ("advice", "booking", "wait", "remind", "coach", "pay", "group", "consent", "system")


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(f"type IN {NOTIFICATION_TYPES}", name="type_valid"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
        # one notification per (user, dedupe key): reminders and trial notices are not repeated
        Index(
            "ux_notifications_dedupe", "user_id", "dedupe_key", unique=True, postgresql_where="dedupe_key IS NOT NULL"
        ),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(400))
    link: Mapped[str | None] = mapped_column(String(160))  # app route, e.g. /program
    action: Mapped[str | None] = mapped_column(String(40))  # label of the action button
    dedupe_key: Mapped[str | None] = mapped_column(String(80))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
