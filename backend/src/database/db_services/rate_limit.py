"""Request-limit counters in Postgres: one atomic upsert per limited request.

Each call owns a short session and commits at once, so a rejected or failed request still counts
(the counter must not roll back with the route's transaction)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import CursorResult, delete
from sqlalchemy.dialects.postgresql import insert

from src.database.db import SessionLocal
from src.database.models import RateLimitHit


async def hit(bucket: str, window_start: datetime) -> int:
    """Count this request in its window and return the number of hits so far, this one included."""
    stmt = (
        insert(RateLimitHit)
        .values(bucket=bucket, window_start=window_start, hits=1)
        .on_conflict_do_update(
            index_elements=[RateLimitHit.bucket, RateLimitHit.window_start],
            set_={"hits": RateLimitHit.hits + 1},
        )
        .returning(RateLimitHit.hits)
    )
    async with SessionLocal() as db:
        count = await db.scalar(stmt)
        await db.commit()
    return count or 1


async def purge(older_than: timedelta = timedelta(hours=2)) -> int:
    """Background-job body: drop windows that ended long ago. Owns its session."""
    async with SessionLocal() as db:
        result = await db.execute(
            delete(RateLimitHit).where(RateLimitHit.window_start < datetime.now(UTC) - older_than)
        )
        await db.commit()
        return cast(CursorResult, result).rowcount or 0


async def reset() -> None:
    """Forget every counter (tests, operator)."""
    async with SessionLocal() as db:
        await db.execute(delete(RateLimitHit))
        await db.commit()
