from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.auth.dependencies import require_admin
from src.database.db_services import chunk as chunk_db
from src.database.db_services.chunk import ChunkFilters
from src.database.models import PostureGroup
from src.routes.assets import asset_out
from src.routes.deps import DbDep
from src.schemas.chunk import ChunkOut, ChunkSummaryOut
from src.schemas.common import Page
from src.shared.errors import NotFoundError

router = APIRouter(prefix="/api/v1/chunks", tags=["chunks"], dependencies=[Depends(require_admin)])


@router.get("", response_model=Page[ChunkSummaryOut])
async def list_chunks(
    db: DbDep,
    posture_group: PostureGroup | None = None,
    asana: Annotated[str | None, Query(max_length=100, description="Sanskrit name, case-insensitive")] = None,
    section: Annotated[str | None, Query(max_length=100, description="e.g. Working, Cautions")] = None,
    safety_critical: bool | None = None,
    level: Annotated[int | None, Query(ge=0, le=1, description="0 = pose/variation header")] = None,
    document_id: uuid.UUID | None = None,
    include_inactive: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ChunkSummaryOut]:
    filters = ChunkFilters(
        posture_group=posture_group,
        asana=asana,
        section=section,
        safety_critical=safety_critical,
        level=level,
        document_id=document_id,
        include_inactive=include_inactive,
    )
    chunks, total = await chunk_db.list_chunks(db, filters, limit=limit, offset=offset)
    return Page(items=[ChunkSummaryOut.model_validate(c) for c in chunks], total=total, limit=limit, offset=offset)


@router.get("/{chunk_id}", response_model=ChunkOut)
async def get_chunk(db: DbDep, chunk_id: uuid.UUID) -> ChunkOut:
    chunk = await chunk_db.get_chunk(db, chunk_id)
    if chunk is None:
        raise NotFoundError(f"Chunk {chunk_id} not found")
    parent = await chunk_db.get_chunk(db, chunk.parent_chunk_id) if chunk.parent_chunk_id else None
    assets = (await chunk_db.assets_for_chunks(db, [chunk.chunk_id]))[chunk.chunk_id]
    out = ChunkOut.model_validate(chunk)
    out.parent = ChunkSummaryOut.model_validate(parent) if parent else None
    out.figures = [asset_out(a) for a in assets]
    return out
