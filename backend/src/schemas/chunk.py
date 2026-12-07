from __future__ import annotations

import uuid
from typing import Any

from pydantic import Field

from src.database.models import Collection, PostureGroup
from src.schemas.asset import AssetOut
from src.schemas.common import FromOrm


class ChunkSummaryOut(FromOrm):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    source_id: str
    collection: Collection
    parent_chunk_id: uuid.UUID | None
    chunk_level: int
    asana_sanskrit: str | None
    asana_en: str | None
    variation: str | None
    section: str | None
    section_path: list[str]
    posture_group: PostureGroup | None
    page_start: int | None
    page_end: int | None
    safety_critical: bool
    token_count: int
    is_active: bool


class ChunkOut(ChunkSummaryOut):
    content: str
    content_for_embedding: str
    metadata: dict[str, Any] = Field(validation_alias="metadata_")
    parent: ChunkSummaryOut | None = None
    # Not named "assets": ChunkOut is validated from the ORM row, and Chunk.assets is
    # a lazy relationship -- touching it in an async session raises MissingGreenlet.
    figures: list[AssetOut] = Field(default_factory=list)
