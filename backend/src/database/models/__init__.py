"""Tüm modeller burada import edilir; Alembic autogenerate metadata'yı buradan görür."""

from src.database.models.asset import Asset, ChunkAsset
from src.database.models.chunk import Chunk
from src.database.models.document import Document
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
    "Collection",
    "DocStatus",
    "Document",
    "PostureGroup",
    "Source",
]
