from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from src.database.models import Collection, PostureGroup
from src.schemas.chunk import ChunkSummaryOut


class SearchFilters(BaseModel):
    """Also used by the answer endpoint."""

    posture_group: PostureGroup | None = None
    asana: str | None = Field(
        None, max_length=100, description="Sanskrit pose name, case-insensitive (e.g. 'vrksasana')"
    )
    section: str | None = Field(None, max_length=100, description="Section name, case-insensitive (e.g. 'Cautions')")
    safety_critical: bool | None = None
    collection: Collection | None = None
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
