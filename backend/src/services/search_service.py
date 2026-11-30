"""Search.

    lexical   Postgres full-text (Phase 3)
    semantic  pgvector cosine similarity over chunk embeddings (Phase 5)
    hybrid    RRF of full-text (any term) and semantic (Phase 6)
Candidate retrieval lives in services/retrieval.py (shared with the eval runner).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Chunk
from src.embeddings.base import EmbeddingProvider
from src.repositories import chunk_repo
from src.repositories.chunk_repo import ChunkFilters
from src.glossary.bridge import QueryBridge
from src.services.retrieval import prepare_query, retrieve

SEARCH_MODES = ("lexical", "semantic", "hybrid")


@dataclass(slots=True, frozen=True)
class SearchHitView:
    chunk: Chunk
    score: float
    headline: str
    parent: Chunk | None
    asset_ids: list[uuid.UUID]


@dataclass(slots=True, frozen=True)
class SearchResultView:
    query: str
    mode: str
    hits: list[SearchHitView]
    took_ms: float
    expanded_query: str | None = None  # set when the glossary added terms
    matched_terms: tuple[str, ...] = ()


async def search(
    session: AsyncSession,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    mode: str = "lexical",
    embedder: EmbeddingProvider | None = None,
    bridge: QueryBridge | None = None,
) -> SearchResultView:
    started = time.perf_counter()
    if mode not in SEARCH_MODES:  # guarded by the request schema; kept as a safety net
        raise ValueError(f"Unsupported search mode {mode!r}")
    retrieval_query, matches = prepare_query(query, mode, bridge)
    hits = await retrieve(session, mode, retrieval_query, filters, top_k=top_k, embedder=embedder)

    # Enrich in two batched queries (not one per hit): parent headers and linked figures.
    parent_ids = list({h.chunk.parent_chunk_id for h in hits if h.chunk.parent_chunk_id})
    parents = await chunk_repo.get_chunks(session, parent_ids)
    assets = await chunk_repo.assets_for_chunks(session, [h.chunk.chunk_id for h in hits])

    views = [
        SearchHitView(
            chunk=h.chunk,
            score=h.score,
            headline=h.headline,
            parent=parents.get(h.chunk.parent_chunk_id) if h.chunk.parent_chunk_id else None,
            asset_ids=[a.asset_id for a in assets.get(h.chunk.chunk_id, [])],
        )
        for h in hits
    ]
    return SearchResultView(
        query=query,
        mode=mode,
        hits=views,
        took_ms=round((time.perf_counter() - started) * 1000, 1),
        expanded_query=retrieval_query if matches else None,
        matched_terms=tuple(dict.fromkeys(m.term.term_id for m in matches)),
    )
