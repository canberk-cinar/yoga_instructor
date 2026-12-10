from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(
        None, pattern=r"^[A-Za-z0-9_-]{1,64}$", description="Continue a conversation; omitted = new thread"
    )
    coach: str | None = Field(
        None,
        max_length=16,
        description="Coach slug (GET /coaches). New thread: omitted = lina. Existing thread: omitted or the same one.",
    )


class CitationOut(BaseModel):
    n: int
    chunk_id: uuid.UUID
    section_path: list[str]
    pages: str
    safety_critical: bool
    source: str | None = Field(None, description="Label of an official source; null for book chunks")
    collection: str | None = None


class ChatResponse(BaseModel):
    thread_id: str
    coach: str
    turn_id: uuid.UUID | None = Field(None, description="For /feedback; null if the turn could not be recorded")
    reply: str = Field(description="Markdown; citations as [n]")
    reply_kind: str = Field(
        description="answer | abstain | emergency | refusal | fallback | general_mode | referral | error"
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
    safety: dict[str, Any] = Field(
        description="Screener result for consented personal-health questions: mode, decisions"
    )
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


class ThreadOut(BaseModel):
    thread_id: str
    coach: str
    created_at: datetime
    last_seen_at: datetime


class HistoryMessageOut(BaseModel):
    role: str = Field(description="user | assistant")
    content: str = Field(description="User lines are the masked text the coach saw; empty when redacted")
    redacted: bool = Field(description="True for user lines that were never stored (emergency, health without consent)")


class QuotaOut(BaseModel):
    used: int
    limit: int
    remaining: int
    resets_at: datetime | None = Field(description="When the oldest counted request leaves the 24 h window")
