"""All models are imported here so Alembic autogenerate sees the full metadata."""

from src.database.models.asset import Asset, ChunkAsset
from src.database.models.chunk import Chunk
from src.database.models.document import Document
from src.database.models.embedding import ChunkEmbedding
from src.database.models.enums import (
    AssetKind,
    ChunkAssetRole,
    Collection,
    DocStatus,
    PostureGroup,
)
from src.database.models.source import Source

__all__ = [
    "Asset",
    "AssetKind",
    "Chunk",
    "ChunkAsset",
    "ChunkAssetRole",
    "ChunkEmbedding",
    "Collection",
    "DocStatus",
    "Document",
    "PostureGroup",
    "Source",
]
