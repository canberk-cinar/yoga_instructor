from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(
        None, pattern=r"^[A-Za-z0-9_-]{1,64}$", description="Continue a conversation; omitted = new thread"
    )


class CitationOut(BaseModel):
    n: int
    chunk_id: uuid.UUID
    section_path: list[str]
    pages: str
    safety_critical: bool


class ChatResponse(BaseModel):
    thread_id: str
    reply: str = Field(description="Markdown; citations as [n]")
    reply_kind: str = Field(description="answer | abstain | emergency | refusal | fallback | general_mode | error")
    language: str
    intent: str | None
    personal_health_context: bool
    route_source: str | None = Field(description="llm | rules (rules = LLM router failed)")
    citations: list[CitationOut]
    sufficiency: dict[str, Any]
    retrieval_attempts: int
    abstain_reason: str | None
    model: str | None
    trace: list[dict[str, Any]]
    errors: list[dict[str, str]]
