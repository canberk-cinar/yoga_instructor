"""Retrieval metrics. Pure functions over ranked chunk-id lists; no I/O.

A query has graded relevance: {chunk_id: grade}, grade 1 = partly relevant,
2 = answers the question directly. Chunks not in the dict are grade 0.

    hit@k      1 if any relevant chunk is in the top k
    recall@k   share of the relevant chunks found in the top k
    mrr@k      1 / rank of the first relevant chunk (0 if none in top k)
    ndcg@k     graded ranking quality, 1.0 = ideal order
"""

from __future__ import annotations

import math
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

Ranked = list[uuid.UUID]
Grades = dict[uuid.UUID, int]

KS = (5, 10)


def hit_at_k(ranked: Ranked, grades: Grades, k: int) -> float:
    return float(any(grades.get(c, 0) > 0 for c in ranked[:k]))


def recall_at_k(ranked: Ranked, grades: Grades, k: int) -> float:
    relevant = {c for c, g in grades.items() if g > 0}
    if not relevant:
        return 0.0
    return len(relevant & set(ranked[:k])) / len(relevant)


def mrr_at_k(ranked: Ranked, grades: Grades, k: int) -> float:
    for rank, chunk_id in enumerate(ranked[:k], start=1):
        if grades.get(chunk_id, 0) > 0:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked: Ranked, grades: Grades, k: int) -> float:
    """Gain = 2^grade - 1, discount = 1 / log2(rank + 1)."""

    def dcg(gs: list[int]) -> float:
        return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(gs))

    ideal = sorted((g for g in grades.values() if g > 0), reverse=True)[:k]
    if not ideal:
        return 0.0
    return dcg([grades.get(c, 0) for c in ranked[:k]]) / dcg(ideal)


def query_metrics(ranked: Ranked, grades: Grades) -> dict[str, float]:
    out: dict[str, float] = {}
    for k in KS:
        out[f"hit@{k}"] = hit_at_k(ranked, grades, k)
        out[f"recall@{k}"] = recall_at_k(ranked, grades, k)
    out["mrr@10"] = mrr_at_k(ranked, grades, 10)
    out["ndcg@10"] = ndcg_at_k(ranked, grades, 10)
    return out


@dataclass(slots=True)
class QueryResult:
    qid: str
    metrics: dict[str, float]
    tags: dict[str, str] = field(default_factory=dict)  # lang, type, shared_terms


def aggregate(results: list[QueryResult], by: str | None = None) -> dict[str, dict[str, float]]:
    """Mean of every metric, overall (by=None) or grouped by a tag."""
    groups: dict[str, list[QueryResult]] = defaultdict(list)
    for r in results:
        groups["all" if by is None else r.tags.get(by, "?")].append(r)
    return {
        name: {
            "n": len(rs),
            **{m: round(sum(r.metrics[m] for r in rs) / len(rs), 4) for m in rs[0].metrics},
        }
        for name, rs in sorted(groups.items())
    }
