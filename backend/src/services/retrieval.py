"""Query preparation for every search mode (pure; the DB part is db_services/search.py).

    lexical   full-text, all terms required (websearch_to_tsquery) — for typed keyword search
    semantic  bge-m3 cosine similarity
    hybrid    RRF of lexical(any term) + semantic, each over CANDIDATES results

The hybrid lexical leg uses OR ("any term") on purpose: Phase 4 measured that AND
semantics drop natural-language questions to zero hits (every question word becomes
mandatory). A cross-encoder reranker was measured and rejected (ADR 0002).
"""

from __future__ import annotations

import anyio.to_thread

from src.services.embedding.base import EmbeddingProvider
from src.services.glossary.bridge import Match, QueryBridge
from src.shared.errors import ServiceUnavailableError

CANDIDATES = 50  # per leg, before fusion
EXPANDABLE_MODES = {"semantic", "hybrid", "lexical_any"}


def prepare_query(query: str, mode: str, bridge: QueryBridge | None) -> tuple[str, list[Match]]:
    """Glossary expansion (Turkish names -> English/Sanskrit). Not for `lexical`:
    with AND semantics every added name would become a required term."""
    if bridge is None or mode not in EXPANDABLE_MODES:
        return query, []
    return bridge.expand(query)


async def embed_query(embedder: EmbeddingProvider | None, query: str) -> list[float]:
    if embedder is None:
        raise ServiceUnavailableError("Semantic search is disabled: set YOGA_EMBEDDING_ENABLED=true and restart")
    # CPU-bound (bge-m3 bf16 on the dev CPU: p50 ~160 ms); keep it off the event loop.
    return await anyio.to_thread.run_sync(embedder.embed_query, query)
