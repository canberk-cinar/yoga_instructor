"""In-app notifications: write (deduplicated), list, unread count, mark read, retention."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Notification
from src.shared.errors import NotFoundError

RETENTION = timedelta(days=90)


async def notify(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    type: str,
    title: str,
    body: str,
    link: str | None = None,
    action: str | None = None,
    dedupe_key: str | None = None,
) -> bool:
    """Adds one notification; with `dedupe_key` a second one with the same key is skipped.
    Returns True when written. Never put health details in the text. Commits."""
    stmt = insert(Notification).values(
        user_id=user_id, type=type, title=title[:120], body=body[:400], link=link, action=action, dedupe_key=dedupe_key
    )
    if dedupe_key is not None:
        stmt = stmt.on_conflict_do_nothing(
            index_elements=[Notification.user_id, Notification.dedupe_key],
            index_where=Notification.dedupe_key.is_not(None),
        )
    result = await db.execute(stmt.returning(Notification.notification_id))
    await db.commit()
    return result.scalar_one_or_none() is not None


async def list_for(
    db: AsyncSession, user_id: uuid.UUID, *, unread_only: bool = False, types: list[str] | None = None, limit: int = 50
) -> list[Notification]:
    stmt = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    if types:
        stmt = stmt.where(Notification.type.in_(types))
    return list((await db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit))).all())


async def unread_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(
        await db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


async def mark_read(db: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID) -> None:
    row = await db.get(Notification, notification_id)
    if row is None or row.user_id != user_id:
        raise NotFoundError("Unknown notification")
    row.read_at = row.read_at or datetime.now(UTC)
    await db.commit()


async def mark_all_read(db: AsyncSession, user_id: uuid.UUID) -> int:
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()
    return cast(CursorResult, result).rowcount or 0


async def purge_old(db: AsyncSession) -> int:
    """Housekeeping: drop notifications older than the retention period. Commits."""
    result = await db.execute(delete(Notification).where(Notification.created_at < datetime.now(UTC) - RETENTION))
    await db.commit()
    return cast(CursorResult, result).rowcount or 0
