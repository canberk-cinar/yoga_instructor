from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import NotFoundError
from src.database.models import Asset, Chunk
from src.repositories import chunk_repo
from src.repositories.chunk_repo import ChunkFilters


@dataclass(slots=True, frozen=True)
class ChunkView:
    chunk: Chunk
    parent: Chunk | None  # the pose / variation header chunk, if any
    assets: list[Asset]


async def list_chunks(
    session: AsyncSession, filters: ChunkFilters, *, limit: int, offset: int
) -> tuple[list[Chunk], int]:
    return await chunk_repo.list_chunks(session, filters, limit=limit, offset=offset)


async def get_chunk(session: AsyncSession, chunk_id: uuid.UUID) -> ChunkView:
    chunk = await chunk_repo.get_chunk(session, chunk_id)
    if chunk is None:
        raise NotFoundError(f"Chunk {chunk_id} not found")
    parent = await chunk_repo.get_chunk(session, chunk.parent_chunk_id) if chunk.parent_chunk_id else None
    assets = (await chunk_repo.assets_for_chunks(session, [chunk.chunk_id]))[chunk.chunk_id]
    return ChunkView(chunk=chunk, parent=parent, assets=assets)
