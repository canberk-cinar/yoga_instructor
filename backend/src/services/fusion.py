"""Reciprocal Rank Fusion (Cormack et al., 2009).

    score(d) = sum over lists L of  weight_L / (k + rank_L(d))      rank starts at 1

Uses ranks only, never the raw scores: ts_rank_cd (unbounded, ~0.01-2) and cosine
similarity (~0.3-0.7) are not on comparable scales, so adding them would let one
retriever dominate arbitrarily. k damps the head of each list: with k=60 the gap
between rank 1 and rank 2 is small, so a document found by both retrievers beats
one that is top-ranked by only one of them.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from typing import Any, Protocol, TypeVar, cast

RRF_K = 60


class _HasChunk(Protocol):
    @property
    def chunk(self) -> Any: ...  # needs .chunk_id

    @property
    def score(self) -> float: ...


H = TypeVar("H", bound=_HasChunk)  # a dataclass hit, e.g. db_services.chunk.ChunkHit


def rrf[H: _HasChunk](
    ranked_lists: list[list[H]],
    *,
    k: int = RRF_K,
    weights: list[float] | None = None,
    top_k: int | None = None,
) -> list[H]:
    """Fuse ranked lists into one. The returned hits carry the fused score; the
    headline comes from the first list that contains the chunk (lexical first
    when called as [lexical, semantic], so matched terms stay highlighted)."""
    weights = weights or [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("one weight per ranked list")
    scores: dict[uuid.UUID, float] = {}
    first_seen: dict[uuid.UUID, H] = {}
    for hits, weight in zip(ranked_lists, weights, strict=True):
        for rank, hit in enumerate(hits, start=1):
            cid = hit.chunk.chunk_id
            scores[cid] = scores.get(cid, 0.0) + weight / (k + rank)
            first_seen.setdefault(cid, hit)
    # ties broken by chunk_id for a deterministic order
    order = sorted(scores, key=lambda cid: (-scores[cid], str(cid)))
    fused = [replace(cast(Any, first_seen[cid]), score=scores[cid]) for cid in order]  # hits are dataclasses
    return fused[:top_k] if top_k is not None else fused
