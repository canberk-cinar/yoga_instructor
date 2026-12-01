"""Builds the configured embedding provider. The only place that knows which
class backs which model name, so callers depend on the Protocol only."""

from __future__ import annotations

from pathlib import Path

from src.config import Settings
from src.services.embedding.base import EmbeddingProvider


def local_model_path(settings: Settings) -> Path:
    """Where `prepare-model` stores the converted weights: storage/models/<tag>."""
    return settings.storage_dir / "models" / settings.embedding_model_tag


def get_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_model == "BAAI/bge-m3":
        from src.services.embedding.bge_m3 import BgeM3Provider  # imports torch: only when needed

        return BgeM3Provider(
            model_name=settings.embedding_model,
            model_tag=settings.embedding_model_tag,
            dtype=settings.embedding_dtype,
            max_length=settings.embedding_max_length,
            batch_size=settings.embedding_batch_size,
            local_path=local_model_path(settings),
        )
    raise ValueError(f"No embedding provider for model {settings.embedding_model!r}")
