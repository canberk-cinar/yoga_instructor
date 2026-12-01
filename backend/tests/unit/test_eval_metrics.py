import math
import uuid

import pytest

from src.services.eval_metrics import QueryResult, aggregate, hit_at_k, mrr_at_k, ndcg_at_k, query_metrics, recall_at_k

A, B, C, D = (uuid.uuid4() for _ in range(4))


def test_hit_and_recall():
    grades = {A: 2, B: 1}
    ranked = [C, A, D, B]
    assert hit_at_k(ranked, grades, 1) == 0.0
    assert hit_at_k(ranked, grades, 2) == 1.0
    assert recall_at_k(ranked, grades, 2) == 0.5  # only A of {A, B}
    assert recall_at_k(ranked, grades, 4) == 1.0


def test_mrr_uses_first_relevant_rank():
    assert mrr_at_k([C, D, A], {A: 2}, 10) == pytest.approx(1 / 3)
    assert mrr_at_k([C, D, A], {A: 2}, 2) == 0.0  # outside the cut-off


def test_ndcg_perfect_and_degraded():
    grades = {A: 2, B: 1}
    assert ndcg_at_k([A, B, C], grades, 10) == pytest.approx(1.0)
    swapped = ndcg_at_k([B, A, C], grades, 10)
    assert 0 < swapped < 1
    # hand check: (1/log2(2) + 3/log2(3)) / (3/log2(2) + 1/log2(3))
    assert swapped == pytest.approx((1 + 3 / math.log2(3)) / (3 + 1 / math.log2(3)))


def test_queries_without_relevant_chunks_score_zero_not_error():
    assert query_metrics([A, B], {}) == {
        "hit@5": 0.0,
        "recall@5": 0.0,
        "hit@10": 0.0,
        "recall@10": 0.0,
        "mrr@10": 0.0,
        "ndcg@10": 0.0,
    }
    assert query_metrics([], {A: 2})["hit@10"] == 0.0


def test_aggregate_overall_and_grouped():
    results = [
        QueryResult("1", {"hit@10": 1.0}, {"lang": "en"}),
        QueryResult("2", {"hit@10": 0.0}, {"lang": "en"}),
        QueryResult("3", {"hit@10": 0.0}, {"lang": "tr"}),
    ]
    assert aggregate(results)["all"] == {"n": 3, "hit@10": pytest.approx(0.3333, abs=1e-4)}
    by = aggregate(results, "lang")
    assert by["en"]["hit@10"] == 0.5 and by["tr"]["n"] == 1
