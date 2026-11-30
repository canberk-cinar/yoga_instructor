"""Response/request DTOs for documents, chunks, assets and search.

ORM objects never leave the API: every response is one of these models, built
with `from_attributes=True` from ORM rows. This keeps the HTTP contract stable
even when table columns change, and controls exactly what is exposed.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from src.database.models import DocStatus, PostureGroup

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class _FromOrm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- documents --------------------------------------------------------------


class DocumentOut(_FromOrm):
    document_id: uuid.UUID
    source_id: str
    file_path: str
    title: str | None
    posture_group: PostureGroup | None
    book_page_start: int | None
    page_count: int
    status: DocStatus
    pipeline_version: str
    ingested_at: datetime
    chunk_count: int = 0
    asset_count: int = 0


# --- assets -----------------------------------------------------------------


class AssetOut(_FromOrm):
    asset_id: uuid.UUID
    document_id: uuid.UUID | None
    page: int | None
    bbox: dict[str, float] | None
    width: int | None
    height: int | None
    dpi: int | None
    labels: list[str]
    caption: str | None
    figure_class: str | None
    asana_sanskrit: str | None
    variation: str | None
    file_url: str = ""  # filled by the router: /api/v1/assets/{id}/file


class AssetDetailOut(AssetOut):
    chunk_ids: list[uuid.UUID]


# --- chunks -----------------------------------------------------------------


class ChunkSummaryOut(_FromOrm):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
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
    figures: list[AssetOut] = []


# --- search -----------------------------------------------------------------


class SearchFilters(BaseModel):
    posture_group: PostureGroup | None = None
    asana: str | None = Field(None, description="Sanskrit pose name, case-insensitive (e.g. 'vrksasana')")
    section: str | None = Field(None, description="Section name, case-insensitive (e.g. 'Cautions')")
    safety_critical: bool | None = None
    include_inactive: bool = False


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    mode: Literal["lexical", "semantic", "hybrid"] = Field(
        "lexical",
        description=(
            "lexical = full-text, all terms required; semantic = embeddings; "
            "hybrid = RRF of full-text (any term) and embeddings. semantic/hybrid need YOGA_EMBEDDING_ENABLED"
        ),
    )
    top_k: int = Field(10, ge=1, le=50)
    filters: SearchFilters = SearchFilters()
    use_glossary: bool = Field(
        True, description="Expand Turkish pose names / vocabulary with English and Sanskrit terms (not in lexical mode)"
    )


class SearchHitOut(BaseModel):
    score: float
    headline: str = Field(
        description="lexical: matching fragments with matches wrapped in **…**; semantic: start of the chunk"
    )
    chunk: ChunkSummaryOut
    content: str
    parent: ChunkSummaryOut | None
    asset_ids: list[uuid.UUID]


class SearchResponse(BaseModel):
    query: str
    mode: str
    took_ms: float
    expanded_query: str | None = None
    matched_terms: list[str] = []
    hits: list[SearchHitOut]
