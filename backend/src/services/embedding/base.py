"""The contract every embedding model implements.

Synchronous on purpose: encoding is CPU-bound. Async callers (the API) run it in
a worker thread so the event loop is never blocked.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    model_tag: str  # stored next to every vector, e.g. "bge-m3-bf16"
    dim: int

    def oversize(self, texts: list[str]) -> dict[int, int]:
        """{index: token count} of the texts the model would have to truncate."""
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """L2-normalized vectors, one per text, same order. Raises ValueError on an oversize text."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """L2-normalized vector for a search query."""
        ...
