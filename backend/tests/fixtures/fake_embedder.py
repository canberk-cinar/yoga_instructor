"""A tiny, deterministic stand-in for the real model (which needs ~1.2 GB RAM).

Bag-of-words hashed into 1024 dimensions and L2-normalized: texts that share
words get a high cosine similarity. Good enough to test the plumbing (storage,
vector search, filters, API, eval) without loading bge-m3.
"""

import hashlib
import math
import re

_WORD = re.compile(r"\w+")


class HashingEmbedder:
    model_tag = "fake-hash"
    dim = 1024

    def __init__(self) -> None:
        self.calls = 0

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for word in _WORD.findall(text.lower()):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dim] += 1.0
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / norm for x in v]

    max_words = 1024  # stands in for the real model's token limit

    def oversize(self, texts: list[str]) -> dict[int, int]:
        counts = ((i, len(_WORD.findall(t))) for i, t in enumerate(texts))
        return {i: n for i, n in counts if n > self.max_words}

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)
