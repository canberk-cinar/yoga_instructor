"""Per-user quota for LLM-backed endpoints (rolling 24 h window)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import LLMRequestLog, User
from src.shared.errors import QuotaExceededError

WINDOW = timedelta(hours=24)


async def status(db: AsyncSession, user_id: uuid.UUID) -> tuple[int, datetime | None]:
    """(requests in the rolling window, when the oldest of them leaves it) — for the quota meter."""
    since = datetime.now(UTC) - WINDOW
    used, oldest = (
        await db.execute(
            select(func.count(), func.min(LLMRequestLog.created_at)).where(
                LLMRequestLog.user_id == user_id, LLMRequestLog.created_at > since
            )
        )
    ).one()
    return int(used or 0), (oldest + WINDOW) if oldest else None


async def claim(db: AsyncSession, user_id: uuid.UUID, endpoint: str, limit: int) -> int:
    """Count + insert in one transaction under a lock on the user's row, so concurrent requests at
    limit-1 cannot both pass. Returns the number of requests used including this one. Commits."""
    await db.execute(select(User.user_id).where(User.user_id == user_id).with_for_update())
    since = datetime.now(UTC) - WINDOW
    used = (
        await db.scalar(
            select(func.count())
            .select_from(LLMRequestLog)
            .where(LLMRequestLog.user_id == user_id, LLMRequestLog.created_at > since)
        )
        or 0
    )
    if used >= limit:
        await db.rollback()
        raise QuotaExceededError(f"Daily limit of {limit} requests reached. Try again later.")
    db.add(LLMRequestLog(user_id=user_id, endpoint=endpoint))
    await db.commit()
    return used + 1
