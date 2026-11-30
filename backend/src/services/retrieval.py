"""Candidate retrieval for every search mode, shared by the API and the eval runner.

    lexical   full-text, all terms required (websearch_to_tsquery) — for typed keyword search
    semantic  bge-m3 cosine similarity
    hybrid    RRF of lexical(any term) + semantic, each over CANDIDATES results

The hybrid lexical leg uses OR ("any term") on purpose: Phase 4 measured that
AND semantics drop natural-language questions to zero hits (every question word
becomes mandatory).
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import anyio.to_thread
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import ServiceUnavailableError
from src.embeddings.base import EmbeddingProvider
from src.glossary.bridge import Match, QueryBridge
from src.repositories import chunk_repo
from src.repositories.chunk_repo import ChunkFilters, ChunkHit
from src.services.fusion import RRF_K, rrf

if TYPE_CHECKING:  # importing the module would pull torch into every API process
    from src.embeddings.reranker import CrossEncoderReranker

CANDIDATES = 50  # per leg, before fusion
EXPANDABLE_MODES = {"semantic", "hybrid", "lexical_any"}
RERANK_CANDIDATES = 20  # cross-encoder cost is per pair: keep this small on CPU


def prepare_query(query: str, mode: str, bridge: QueryBridge | None) -> tuple[str, list[Match]]:
    """Glossary expansion (Turkish names -> English/Sanskrit). Not for `lexical`:
    with AND semantics every added name would become a required term."""
    if bridge is None or mode not in EXPANDABLE_MODES:
        return query, []
    return bridge.expand(query)


async def _embed(embedder: EmbeddingProvider | None, query: str) -> list[float]:
    if embedder is None:
        raise ServiceUnavailableError(
            "Semantic search is disabled: set YOGA_EMBEDDING_ENABLED=true and restart"
        )
    # CPU-bound (bge-m3 bf16 on the dev CPU: p50 ~160 ms); keep it off the event loop.
    return await anyio.to_thread.run_sync(embedder.embed_query, query)


async def retrieve(
    session: AsyncSession,
    mode: str,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    embedder: EmbeddingProvider | None = None,
    rrf_k: int = RRF_K,
    weights: tuple[float, float] = (1.0, 1.0),  # (lexical, semantic)
    reranker: CrossEncoderReranker | None = None,
    rerank_candidates: int = RERANK_CANDIDATES,
) -> list[ChunkHit]:
    """Candidates for `mode`; with a reranker, the first `rerank_candidates` are
    re-scored by the cross-encoder and the best `top_k` returned."""
    if reranker is None:
        return await _candidates(
            session, mode, query, filters, top_k=top_k, embedder=embedder, rrf_k=rrf_k, weights=weights
        )
    hits = await _candidates(
        session, mode, query, filters, top_k=max(top_k, rerank_candidates),
        embedder=embedder, rrf_k=rrf_k, weights=weights,
    )
    # Rerank the chunk text itself (not content_for_embedding): the cross-encoder
    # sees query and passage together, the context prefix would only add tokens.
    texts = [f"{' > '.join(h.chunk.section_path)}: {h.chunk.content}" for h in hits]
    scores = await anyio.to_thread.run_sync(reranker.score, query, texts)
    ranked = sorted(zip(hits, scores, strict=True), key=lambda p: (-p[1], str(p[0].chunk.chunk_id)))
    return [replace(h, score=s) for h, s in ranked[:top_k]]


async def _candidates(
    session: AsyncSession,
    mode: str,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    embedder: EmbeddingProvider | None,
    rrf_k: int,
    weights: tuple[float, float],
) -> list[ChunkHit]:
    if mode == "lexical":
        return await chunk_repo.fts_search(session, query, filters, top_k=top_k, match="all")
    if mode == "lexical_any":  # eval only: the hybrid lexical leg on its own
        return await chunk_repo.fts_search(session, query, filters, top_k=top_k, match="any")
    if mode == "semantic":
        vector = await _embed(embedder, query)
        return await chunk_repo.vector_search(session, vector, embedder.model_tag, filters, top_k=top_k)
    if mode == "hybrid":
        vector = await _embed(embedder, query)
        lexical = await chunk_repo.fts_search(session, query, filters, top_k=CANDIDATES, match="any")
        semantic = await chunk_repo.vector_search(
            session, vector, embedder.model_tag, filters, top_k=CANDIDATES
        )
        return rrf([lexical, semantic], k=rrf_k, weights=list(weights), top_k=top_k)
    raise ValueError(f"Unsupported search mode {mode!r}")
