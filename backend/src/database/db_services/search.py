"""Search: candidate retrieval per mode (lexical / semantic / hybrid) and result enrichment.

Shared by the search route, the answer route, the agent (through `retrieve_for_agent`) and
the eval scripts. Query embedding and fusion are pure services; this module owns the queries.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db import SessionLocal
from src.database.db_services import chunk as chunk_db
from src.database.db_services.chunk import ChunkFilters, ChunkHit
from src.database.models import Asset, Chunk
from src.services.embedding.base import EmbeddingProvider
from src.services.fusion import RRF_K, rrf
from src.services.retrieval import CANDIDATES, embed_query
from src.shared.constants import SEARCH_MODES


async def retrieve(
    db: AsyncSession,
    mode: str,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    embedder: EmbeddingProvider | None = None,
    rrf_k: int = RRF_K,
    weights: tuple[float, float] = (1.0, 1.0),  # (lexical, semantic)
) -> list[ChunkHit]:
    if mode == "lexical":
        return await chunk_db.fts_search(db, query, filters, top_k=top_k, match="all")
    if mode == "lexical_any":  # eval only: the hybrid lexical leg on its own
        return await chunk_db.fts_search(db, query, filters, top_k=top_k, match="any")
    if mode == "semantic":
        vector = await embed_query(embedder, query)  # raises when the embedder is off
        assert embedder is not None
        return await chunk_db.vector_search(db, vector, embedder.model_tag, filters, top_k=top_k)
    if mode == "hybrid":
        vector = await embed_query(embedder, query)
        assert embedder is not None
        lexical = await chunk_db.fts_search(db, query, filters, top_k=CANDIDATES, match="any")
        semantic = await chunk_db.vector_search(db, vector, embedder.model_tag, filters, top_k=CANDIDATES)
        return rrf([lexical, semantic], k=rrf_k, weights=list(weights), top_k=top_k)
    raise ValueError(f"Unsupported search mode {mode!r}")


@dataclass(slots=True, frozen=True)
class EnrichedHit:
    hit: ChunkHit
    parent: Chunk | None
    assets: list[Asset]


async def search(
    db: AsyncSession,
    mode: str,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    embedder: EmbeddingProvider | None = None,
) -> list[EnrichedHit]:
    """Hits plus parent headers and linked figures, in two batched queries (not one per hit)."""
    if mode not in SEARCH_MODES:  # guarded by the request schema; kept as a safety net
        raise ValueError(f"Unsupported search mode {mode!r}")
    hits = await retrieve(db, mode, query, filters, top_k=top_k, embedder=embedder)
    parent_ids = list({h.chunk.parent_chunk_id for h in hits if h.chunk.parent_chunk_id})
    parents = await chunk_db.get_chunks(db, parent_ids)
    assets = await chunk_db.assets_for_chunks(db, [h.chunk.chunk_id for h in hits])
    return [
        EnrichedHit(
            h,
            parents.get(h.chunk.parent_chunk_id) if h.chunk.parent_chunk_id else None,
            assets.get(h.chunk.chunk_id, []),
        )
        for h in hits
    ]


async def retrieve_for_agent(
    queries: list[str],
    *,
    mode: str,
    top_k: int,
    embedder: EmbeddingProvider | None,
    domain: str | None = None,
) -> list[ChunkHit]:
    """Agent port: the agent never holds a Session. Runs every query in its own short session,
    keeps the best score per chunk and returns the top_k.
    `domain` limits the sources to one coach's knowledge area."""
    best: dict[uuid.UUID, ChunkHit] = {}
    async with SessionLocal() as db:
        for q in queries:
            for h in await retrieve(db, mode, q, ChunkFilters(domain=domain), top_k=top_k, embedder=embedder):
                if h.chunk.chunk_id not in best or h.score > best[h.chunk.chunk_id].score:
                    best[h.chunk.chunk_id] = h
    return sorted(best.values(), key=lambda h: -h.score)[:top_k]
