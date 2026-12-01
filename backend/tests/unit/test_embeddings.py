import math
import os

import pytest

from src.config import Settings
from src.services.embedding.base import EmbeddingProvider
from src.services.embedding.registry import get_provider
from tests.fixtures.fake_embedder import HashingEmbedder


def test_fake_embedder_satisfies_the_protocol():
    e = HashingEmbedder()
    assert isinstance(e, EmbeddingProvider)
    (v,) = e.embed_documents(["People with vertigo"])
    assert len(v) == 1024 and math.isclose(sum(x * x for x in v), 1.0)


def test_unknown_model_is_rejected():
    s = Settings(database_url="postgresql+asyncpg://x", jwt_secret_key="x" * 32, embedding_model="nope/model")
    with pytest.raises(ValueError, match="No embedding provider"):
        get_provider(s)


@pytest.mark.skipif(
    os.environ.get("YOGA_RUN_MODEL_TESTS") != "1",
    reason="loads the real bge-m3 (~1.2 GB RAM); run with YOGA_RUN_MODEL_TESTS=1",
)
def test_bge_m3_cross_lingual_sanity():
    from src.services.embedding.bge_m3 import BgeM3Provider

    m = BgeM3Provider(dtype="bfloat16")
    q = m.embed_query("Vertigo olan biri denge pozlarında nelere dikkat etmeli?")
    good, bad = m.embed_documents(
        [
            "People with inner ear or balance disorders should practice standing balances near a wall.",
            "The diaphragm divides the torso into the thoracic and abdominal cavities.",
        ]
    )
    cos = lambda a, b: sum(x * y for x, y in zip(a, b, strict=True))  # noqa: E731
    assert len(q) == 1024 and math.isclose(sum(x * x for x in q), 1.0, rel_tol=1e-3)
    assert cos(q, good) > cos(q, bad)
