from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from src.schemas.search import SearchFilters


class AnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    filters: SearchFilters = SearchFilters()
    n_sources: int = Field(8, ge=1, le=20, description="Chunks given to the model as context")
    use_glossary: bool = True


class AnswerClaimOut(BaseModel):
    text: str
    chunk_ids: list[uuid.UUID]


class AnswerSourceOut(BaseModel):
    source_id: str  # S1..Sn, as shown to the model
    chunk_id: uuid.UUID
    section_path: list[str]
    page_start: int | None
    page_end: int | None
    safety_critical: bool
    cited: bool


class AnswerUsageOut(BaseModel):
    input_tokens: int
    output_tokens: int
    cache_read_input_tokens: int
    cache_creation_input_tokens: int


class AnswerResponse(BaseModel):
    question: str
    answerable: bool
    abstain_reason: str | None = Field(
        description="no_sources | model_abstained | no_supported_claims | refused; null when answered"
    )
    claims: list[AnswerClaimOut]
    missing_information: str | None
    cites_safety_content: bool = Field(
        description="A cited chunk is safety-critical; must pass the (future) safety layer before end users see it"
    )
    sources: list[AnswerSourceOut]
    expanded_query: str | None
    model: str | None
    usage: AnswerUsageOut
    dropped_citations: int
    dropped_claims: int
    took_ms: float
