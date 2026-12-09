"""Which coaches have something to cite: the domains that hold active chunks."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Chunk, Source


async def ready_domains(db: AsyncSession) -> set[str]:
    rows = await db.scalars(
        select(Source.domain)
        .join(Chunk, Chunk.source_id == Source.source_id)
        .where(Chunk.is_active.is_(True))
        .distinct()
    )
    return set(rows.all())
