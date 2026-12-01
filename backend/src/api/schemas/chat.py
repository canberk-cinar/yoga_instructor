from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(
        None, pattern=r"^[A-Za-z0-9_-]{1,64}$", description="Continue a conversation; omitted = new thread"
    )
    user_id: uuid.UUID | None = Field(
        None, description="Pseudonymous user id; needed for consent. Anonymous = no personal health processing"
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
    reply_kind: str = Field(description="answer | abstain | emergency | refusal | fallback | general_mode | referral | error"
    )
    language: str
    intent: str | None
    personal_health_context: bool
    privacy: dict[str, Any] = Field(
        description="personal_health, consented, conditions (codes), red_flags, pii (kinds masked), blocked"
    )
    route_source: str | None = Field(description="llm | rules (rules = LLM router failed)")
    citations: list[CitationOut]
    sufficiency: dict[str, Any]
    safety: dict[str, Any] = Field(description="Screener result for consented personal-health questions: mode, decisions")
    lesson: dict[str, Any] = Field(
        description="Lesson plan turn: profile, defaulted fields, plan, source (llm|baseline), attempts, violations"
    )
    intake: dict[str, Any] = Field(description="Open lesson intake: rounds asked, fields collected so far")
    removed_claims: list[dict[str, str]] = Field(description="Claims dropped by the output guard, with the reason")
    retrieval_attempts: int
    abstain_reason: str | None
    model: str | None
    trace: list[dict[str, Any]]
    errors: list[dict[str, str]]


# --- consent -------------------------------------------------------------------


class ConsentTextOut(BaseModel):
    scope: str
    version: str
    lang: str
    sha256: str
    text: str


class ConsentGrantIn(BaseModel):
    scope: str = Field(pattern=r"^(health_data|cross_border_llm)$")
    text_version: str
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ConsentStatusOut(BaseModel):
    user_id: uuid.UUID
    scopes: dict[str, dict[str, Any]] = Field(description="active consents per scope: text_version, granted_at")
    health_processing_allowed: bool


class ErasureOut(BaseModel):
    withdrawn: int
    threads_deleted: int
