"""Which user owns which agent thread, so a user's conversations can be erased."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import ChatThread
from src.shared.coaches import DEFAULT_COACH
from src.shared.errors import ConflictError, NotFoundError


class ThreadNotFound(NotFoundError):
    """Unknown thread, or one owned by someone else (same error: do not reveal existence)."""


class ThreadCoachMismatch(ConflictError):
    """The thread belongs to another coach: a conversation never changes coach."""


async def claim(db: AsyncSession, thread_id: str, user_id: uuid.UUID, coach: str | None = None) -> str:
    """Create the thread for `user_id` or refresh it; another owner -> ThreadNotFound. Returns the
    thread's coach: `coach` for a new thread, the stored one for an existing thread (`coach` omitted
    or equal; a different one -> ThreadCoachMismatch). Commits."""
    row = await db.get(ChatThread, thread_id, with_for_update=True)
    if row is not None and row.user_id != user_id:
        raise ThreadNotFound("Unknown thread")
    if row is not None and coach is not None and row.coach != coach:
        raise ThreadCoachMismatch(f"This conversation is with {row.coach}; start a new one to talk to {coach}.")
    chosen = row.coach if row is not None else (coach or DEFAULT_COACH)
    stmt = insert(ChatThread).values(thread_id=thread_id, user_id=user_id, coach=chosen)
    await db.execute(
        stmt.on_conflict_do_update(index_elements=[ChatThread.thread_id], set_={"last_seen_at": datetime.now(UTC)})
    )
    await db.commit()
    return chosen


async def owner_of(db: AsyncSession, thread_id: str) -> uuid.UUID | None:
    row = await db.get(ChatThread, thread_id)
    return row.user_id if row else None


async def threads_of(db: AsyncSession, user_id: uuid.UUID, coach: str | None = None) -> list[ChatThread]:
    """The user's conversations, most recent first (optionally one coach's)."""
    stmt = select(ChatThread).where(ChatThread.user_id == user_id)
    if coach is not None:
        stmt = stmt.where(ChatThread.coach == coach)
    return list((await db.scalars(stmt.order_by(ChatThread.last_seen_at.desc()))).all())


async def list_for_user(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    return list((await db.scalars(select(ChatThread.thread_id).where(ChatThread.user_id == user_id))).all())


async def forget(db: AsyncSession, thread_ids: list[str]) -> None:
    """Delete ownership rows (after the checkpoints were deleted). Commits."""
    if thread_ids:
        await db.execute(delete(ChatThread).where(ChatThread.thread_id.in_(thread_ids)))
    await db.commit()
