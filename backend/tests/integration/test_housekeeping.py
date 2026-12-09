import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from src.database.db import SessionLocal
from src.database.db_services import housekeeping as housekeeping_db
from src.database.db_services import rate_limit as rate_limit_db
from src.database.models import LLMRequestLog, RateLimitHit, RefreshToken
from tests.factories import make_user


async def _count(model) -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_hits_count_per_window_and_survive_new_sessions(client):
    await rate_limit_db.reset()
    w1 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert [await rate_limit_db.hit("t:a", w1) for _ in range(3)] == [1, 2, 3]
    assert await rate_limit_db.hit("t:b", w1) == 1  # other client
    assert await rate_limit_db.hit("t:a", w1 + timedelta(minutes=1)) == 1  # next window
    await rate_limit_db.reset()


async def test_concurrent_hits_are_not_lost(client):
    import asyncio

    await rate_limit_db.reset()
    w = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    counts = await asyncio.gather(*(rate_limit_db.hit("t:race", w) for _ in range(10)))
    assert sorted(counts) == list(range(1, 11))
    await rate_limit_db.reset()


async def test_housekeeping_removes_only_stale_rows(client):
    user, _ = await make_user()
    now = datetime.now(UTC)
    old, fresh = uuid.uuid4(), uuid.uuid4()
    async with SessionLocal() as db:
        db.add_all(
            [
                RefreshToken(token_id=old, user_id=user.user_id, family_id=old, expires_at=now - timedelta(days=1)),
                RefreshToken(token_id=fresh, user_id=user.user_id, family_id=fresh, expires_at=now + timedelta(days=1)),
                LLMRequestLog(user_id=user.user_id, endpoint="chat", created_at=now - timedelta(days=3)),
                LLMRequestLog(user_id=user.user_id, endpoint="chat", created_at=now),
                RateLimitHit(bucket="t:old", window_start=now - timedelta(hours=5), hits=1),
                RateLimitHit(bucket="t:new", window_start=now, hits=1),
            ]
        )
        await db.commit()

    removed = await housekeeping_db.run_once()
    assert removed["refresh_tokens"] >= 1 and removed["llm_request_logs"] >= 1 and removed["rate_limit_hits"] >= 1
    assert -1 not in removed.values()

    async with SessionLocal() as db:
        tokens = set(
            (await db.scalars(select(RefreshToken.token_id).where(RefreshToken.user_id == user.user_id))).all()
        )
        buckets = set((await db.scalars(select(RateLimitHit.bucket))).all())
        endpoints = (
            await db.scalars(select(LLMRequestLog.created_at).where(LLMRequestLog.user_id == user.user_id))
        ).all()
    assert fresh in tokens and old not in tokens
    assert "t:new" in buckets and "t:old" not in buckets
    assert len(endpoints) == 1
    await rate_limit_db.reset()
