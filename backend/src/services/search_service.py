"""Search.

    lexical   Postgres full-text (Phase 3)
    semantic  pgvector cosine similarity over chunk embeddings (Phase 5)
Phase 6 adds `hybrid` (RRF of both) behind the same request/response shapes.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import anyio.to_thread
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import ServiceUnavailableError
from src.database.models import Chunk
from src.embeddings.base import EmbeddingProvider
from src.repositories import chunk_repo
from src.repositories.chunk_repo import ChunkFilters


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


async def search(
    session: AsyncSession,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    mode: str = "lexical",
    embedder: EmbeddingProvider | None = None,
) -> SearchResultView:
    started = time.perf_counter()
    if mode == "lexical":
        hits = await chunk_repo.fts_search(session, query, filters, top_k=top_k)
    elif mode == "semantic":
        if embedder is None:
            raise ServiceUnavailableError(
                "Semantic search is disabled: set YOGA_EMBEDDING_ENABLED=true and restart"
            )
        # Encoding is CPU-bound (bge-m3 bf16 on the dev CPU: p50 ~160 ms, p95 ~380 ms);
        # run it off the event loop so other requests are not blocked.
        vector = await anyio.to_thread.run_sync(embedder.embed_query, query)
        hits = await chunk_repo.vector_search(
            session, vector, embedder.model_tag, filters, top_k=top_k
        )
    else:  # guarded by the request schema; kept as a safety net
        raise ValueError(f"Unsupported search mode {mode!r}")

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
        query=query, mode=mode, hits=views, took_ms=round((time.perf_counter() - started) * 1000, 1)
    )
