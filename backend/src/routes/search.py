from __future__ import annotations

import time

from fastapi import APIRouter, Depends

from src.auth.dependencies import require_admin
from src.database.db_services import search as search_db
from src.database.db_services.chunk import ChunkFilters
from src.routes.deps import BridgeDep, DbDep, EmbedderDep
from src.schemas.chunk import ChunkSummaryOut
from src.schemas.search import SearchFilters, SearchHitOut, SearchRequest, SearchResponse
from src.services.retrieval import prepare_query

router = APIRouter(prefix="/api/v1/search", tags=["search"], dependencies=[Depends(require_admin)])


def to_filters(f: SearchFilters) -> ChunkFilters:
    return ChunkFilters(
        posture_group=f.posture_group,
        asana=f.asana,
        section=f.section,
        safety_critical=f.safety_critical,
        collection=f.collection,
        include_inactive=f.include_inactive,
    )


@router.post("", response_model=SearchResponse)
async def search(db: DbDep, embedder: EmbedderDep, bridge: BridgeDep, req: SearchRequest) -> SearchResponse:
    started = time.perf_counter()
    query, matches = prepare_query(req.query, req.mode, bridge if req.use_glossary else None)
    hits = await search_db.search(db, req.mode, query, to_filters(req.filters), top_k=req.top_k, embedder=embedder)
    return SearchResponse(
        query=req.query,
        mode=req.mode,
        took_ms=round((time.perf_counter() - started) * 1000, 1),
        expanded_query=query if matches else None,
        matched_terms=list(dict.fromkeys(m.term.term_id for m in matches)),
        hits=[
            SearchHitOut(
                score=e.hit.score,
                headline=e.hit.headline,
                chunk=ChunkSummaryOut.model_validate(e.hit.chunk),
                content=e.hit.chunk.content,
                parent=ChunkSummaryOut.model_validate(e.parent) if e.parent else None,
                asset_ids=[a.asset_id for a in e.assets],
            )
            for e in hits
        ],
    )
