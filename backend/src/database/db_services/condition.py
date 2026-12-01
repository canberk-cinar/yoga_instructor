"""conditions table: seed loading and reading."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Condition
from src.services.privacy.conditions import ConditionInfo


async def upsert_conditions(session: AsyncSession, version: int, conditions: list[ConditionInfo]) -> int:
    for c in conditions:
        values = {
            "tr_label": c.tr_label,
            "en_label": c.en_label,
            "tr_aliases": list(c.tr_aliases),
            "en_aliases": list(c.en_aliases),
            "is_red_flag": c.is_red_flag,
            "seed_version": version,
        }
        stmt = insert(Condition).values(condition_code=c.code, **values)
        # review_status is not touched: a reviewer's decision survives a reload of the seed.
        await session.execute(stmt.on_conflict_do_update(index_elements=[Condition.condition_code], set_=values))
    await session.commit()
    return len(conditions)


async def load_conditions(session: AsyncSession) -> list[ConditionInfo]:
    rows = (await session.scalars(select(Condition).order_by(Condition.condition_code))).all()
    return [
        ConditionInfo(r.condition_code, r.tr_label, r.en_label, r.is_red_flag, tuple(r.tr_aliases), tuple(r.en_aliases))
        for r in rows
    ]
