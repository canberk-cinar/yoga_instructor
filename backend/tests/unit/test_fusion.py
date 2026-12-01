import uuid

import pytest

from src.database.db_services.chunk import ChunkHit
from src.services.fusion import rrf


class _C:  # minimal stand-in for a Chunk row
    def __init__(self, cid):
        self.chunk_id = cid


A, B, C, D = (uuid.UUID(int=i) for i in range(1, 5))


def hits(*ids, headline="h"):
    return [ChunkHit(chunk=_C(i), score=0.0, headline=headline) for i in ids]


def ids(fused):
    return [h.chunk.chunk_id for h in fused]


def test_document_in_both_lists_beats_single_list_leaders():
    # A is 1st only in list 1, B is 1st only in list 2, C is 2nd in both
    fused = rrf([hits(A, C), hits(B, C)], k=60)
    assert ids(fused)[0] == C
    assert fused[0].score == pytest.approx(2 / 62)


def test_scores_use_ranks_not_raw_scores():
    loud = [ChunkHit(chunk=_C(A), score=1000.0, headline="")]
    quiet = [ChunkHit(chunk=_C(B), score=0.001, headline="")]
    fused = rrf([loud, quiet], k=60)
    assert fused[0].score == fused[1].score  # same rank -> same contribution


def test_weights_and_deterministic_ties():
    fused = rrf([hits(A), hits(B)], k=60, weights=[0.25, 1.0])
    assert ids(fused) == [B, A]
    tie = rrf([hits(B), hits(A)], k=60)
    assert ids(tie) == sorted([A, B], key=str)  # equal scores ordered by chunk_id


def test_headline_comes_from_the_first_list_and_top_k_cuts():
    fused = rrf([hits(A, headline="lexical"), hits(A, B, headline="semantic")], top_k=1)
    assert len(fused) == 1 and fused[0].headline == "lexical"


def test_weight_count_must_match():
    with pytest.raises(ValueError):
        rrf([hits(A), hits(B)], weights=[1.0])
