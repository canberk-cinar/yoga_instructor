"""Queries on `assets` (figure metadata; files live on disk)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Asset, ChunkAsset


async def get_asset(session: AsyncSession, asset_id: uuid.UUID) -> Asset | None:
    return await session.get(Asset, asset_id)


async def linked_chunk_ids(session: AsyncSession, asset_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await session.scalars(select(ChunkAsset.chunk_id).where(ChunkAsset.asset_id == asset_id))
    return list(rows)
