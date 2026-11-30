"""Read API: documents, chunks, assets, search. Admin-only for now.

Routers only translate HTTP <-> service calls and map results to DTOs;
the logic lives in src/services.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from src.api.deps import BridgeDep, EmbedderDep, SessionDep, SettingsDep, require_admin
from src.api.schemas.catalog import (
    AssetDetailOut,
    AssetOut,
    ChunkOut,
    ChunkSummaryOut,
    DocumentOut,
    Page,
    SearchHitOut,
    SearchRequest,
    SearchResponse,
)
from src.database.models import Asset, DocStatus, PostureGroup
from src.repositories.chunk_repo import ChunkFilters
from src.services import asset_service, chunk_service, document_service, search_service

router = APIRouter(dependencies=[Depends(require_admin)])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


def _asset_out(asset: Asset) -> AssetOut:
    out = AssetOut.model_validate(asset)
    out.file_url = f"/api/v1/assets/{asset.asset_id}/file"
    return out


# --- documents --------------------------------------------------------------


@router.get("/documents", response_model=Page[DocumentOut], tags=["documents"])
async def list_documents(
    session: SessionDep,
    posture_group: PostureGroup | None = None,
    status: DocStatus | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[DocumentOut]:
    views, total = await document_service.list_documents(
        session, posture_group=posture_group, status=status, limit=limit, offset=offset
    )
    items = [
        DocumentOut.model_validate(v.document).model_copy(
            update={"chunk_count": v.chunk_count, "asset_count": v.asset_count}
        )
        for v in views
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/documents/{document_id}", response_model=DocumentOut, tags=["documents"])
async def get_document(session: SessionDep, document_id: uuid.UUID) -> DocumentOut:
    v = await document_service.get_document(session, document_id)
    return DocumentOut.model_validate(v.document).model_copy(
        update={"chunk_count": v.chunk_count, "asset_count": v.asset_count}
    )


# --- chunks -----------------------------------------------------------------


@router.get("/chunks", response_model=Page[ChunkSummaryOut], tags=["chunks"])
async def list_chunks(
    session: SessionDep,
    posture_group: PostureGroup | None = None,
    asana: Annotated[str | None, Query(description="Sanskrit name, case-insensitive")] = None,
    section: Annotated[str | None, Query(description="e.g. Working, Cautions")] = None,
    safety_critical: bool | None = None,
    level: Annotated[int | None, Query(ge=0, le=1, description="0 = pose/variation header")] = None,
    document_id: uuid.UUID | None = None,
    include_inactive: bool = False,
    limit: Limit = 50,
    offset: Offset = 0,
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
    chunks, total = await chunk_service.list_chunks(session, filters, limit=limit, offset=offset)
    return Page(
        items=[ChunkSummaryOut.model_validate(c) for c in chunks], total=total, limit=limit, offset=offset
    )


@router.get("/chunks/{chunk_id}", response_model=ChunkOut, tags=["chunks"])
async def get_chunk(session: SessionDep, chunk_id: uuid.UUID) -> ChunkOut:
    v = await chunk_service.get_chunk(session, chunk_id)
    out = ChunkOut.model_validate(v.chunk)
    out.parent = ChunkSummaryOut.model_validate(v.parent) if v.parent else None
    out.figures = [_asset_out(a) for a in v.assets]
    return out


# --- assets -----------------------------------------------------------------


@router.get("/assets/{asset_id}", response_model=AssetDetailOut, tags=["assets"])
async def get_asset(session: SessionDep, asset_id: uuid.UUID) -> AssetDetailOut:
    v = await asset_service.get_asset(session, asset_id)
    return AssetDetailOut(**_asset_out(v.asset).model_dump(), chunk_ids=v.chunk_ids)


@router.get(
    "/assets/{asset_id}/file",
    response_class=FileResponse,
    tags=["assets"],
    responses={200: {"content": {"image/png": {}}}},
)
async def get_asset_file(session: SessionDep, settings: SettingsDep, asset_id: uuid.UUID) -> FileResponse:
    # Source figures are copyrighted (assets.user_visible = false): this stays an
    # admin-only route; end-user features will serve generated illustrations instead.
    v = await asset_service.get_asset(session, asset_id)
    path = asset_service.resolve_file(v.asset, settings.storage_dir)
    return FileResponse(path, media_type=v.asset.mime, headers={"Cache-Control": "private, max-age=3600"})


# --- search -----------------------------------------------------------------


@router.post("/search", response_model=SearchResponse, tags=["search"])
async def search(
    session: SessionDep, embedder: EmbedderDep, bridge: BridgeDep, req: SearchRequest
) -> SearchResponse:
    f = req.filters
    filters = ChunkFilters(
        posture_group=f.posture_group,
        asana=f.asana,
        section=f.section,
        safety_critical=f.safety_critical,
        include_inactive=f.include_inactive,
    )
    result = await search_service.search(
        session, req.query, filters, top_k=req.top_k, mode=req.mode, embedder=embedder,
        bridge=bridge if req.use_glossary else None,
    )
    return SearchResponse(
        query=result.query,
        mode=result.mode,
        took_ms=result.took_ms,
        expanded_query=result.expanded_query,
        matched_terms=list(result.matched_terms),
        hits=[
            SearchHitOut(
                score=h.score,
                headline=h.headline,
                chunk=ChunkSummaryOut.model_validate(h.chunk),
                content=h.chunk.content,
                parent=ChunkSummaryOut.model_validate(h.parent) if h.parent else None,
                asset_ids=h.asset_ids,
            )
            for h in result.hits
        ],
    )
