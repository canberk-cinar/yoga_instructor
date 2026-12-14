"""Device tokens and the queue of notifications waiting to be pushed."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import DeviceToken, Notification, RefreshToken, UserProfile
from src.shared.catalog import wants_push

MAX_DEVICES = 10  # per account; the least recently seen is dropped
# Older rows are never pushed: switching push on must not replay the whole inbox.
PUSH_WINDOW = timedelta(hours=1)


async def register(db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID, token: str, platform: str) -> None:
    """Adds the phone, or moves it to this account (another user signed in on it). Commits."""
    values = {"user_id": user_id, "session_id": session_id, "platform": platform, "last_seen_at": datetime.now(UTC)}
    await db.execute(
        insert(DeviceToken).values(token=token, **values).on_conflict_do_update(index_elements=["token"], set_=values)
    )
    keep = (
        select(DeviceToken.token)
        .where(DeviceToken.user_id == user_id)
        .order_by(DeviceToken.last_seen_at.desc())
        .limit(MAX_DEVICES)
    )
    await db.execute(delete(DeviceToken).where(DeviceToken.user_id == user_id, DeviceToken.token.not_in(keep)))
    await db.commit()


async def unregister(db: AsyncSession, user_id: uuid.UUID, token: str) -> None:
    await db.execute(delete(DeviceToken).where(DeviceToken.token == token, DeviceToken.user_id == user_id))
    await db.commit()


async def forget(db: AsyncSession, tokens: Iterable[str]) -> None:
    """Tokens the push service says no longer exist. Commits."""
    await db.execute(delete(DeviceToken).where(DeviceToken.token.in_(list(tokens))))
    await db.commit()


async def devices_of(db: AsyncSession, user_id: uuid.UUID) -> list[DeviceToken]:
    stmt = select(DeviceToken).where(DeviceToken.user_id == user_id).order_by(DeviceToken.created_at)
    return list((await db.scalars(stmt)).all())


async def reachable(db: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    """Each user's tokens whose login is still alive (signed out / password reset = silent)."""
    live = exists().where(
        RefreshToken.family_id == DeviceToken.session_id,
        RefreshToken.user_id == DeviceToken.user_id,
        RefreshToken.revoked_at.is_(None),
        RefreshToken.expires_at > func.now(),
    )
    rows = await db.execute(
        select(DeviceToken.user_id, DeviceToken.token).where(DeviceToken.user_id.in_(list(user_ids)), live)
    )
    out: dict[uuid.UUID, list[str]] = {}
    for user_id, token in rows:
        out.setdefault(user_id, []).append(token)
    return out


async def switches(db: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, dict[str, bool]]:
    rows = await db.execute(
        select(UserProfile.user_id, UserProfile.notifications).where(UserProfile.user_id.in_(list(user_ids)))
    )
    return {user_id: value or {} for user_id, value in rows}


@dataclass(frozen=True, slots=True)
class Pending:
    token: str
    title: str
    body: str
    link: str | None


async def claim_pending(db: AsyncSession, limit: int = 100) -> list[Pending]:
    """Takes the waiting notifications (marking them handled, so two workers never send one twice) and
    returns one entry per phone that wants it. Commits."""
    waiting = (
        select(Notification.notification_id)
        .where(Notification.pushed_at.is_(None), Notification.created_at > datetime.now(UTC) - PUSH_WINDOW)
        .order_by(Notification.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    rows = (
        await db.execute(
            update(Notification)
            .where(Notification.notification_id.in_(waiting))
            .values(pushed_at=datetime.now(UTC))
            .returning(
                Notification.user_id,
                Notification.type,
                Notification.title,
                Notification.body,
                Notification.link,
                Notification.read_at,
            )
        )
    ).all()
    await db.commit()
    unread = [r for r in rows if r.read_at is None]
    if not unread:
        return []
    users = {r.user_id for r in unread}
    tokens, prefs = await reachable(db, users), await switches(db, users)
    return [
        Pending(token, r.title, r.body, r.link)
        for r in unread
        if wants_push(prefs.get(r.user_id, {}), r.type)
        for token in tokens.get(r.user_id, [])
    ]
