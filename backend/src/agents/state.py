"""Graph state (../../plan.md §2.3, the Q&A subset).

State must survive the checkpointer, so it holds plain JSON-like data — no ORM
objects, no UUID instances. Only `messages` accumulates across turns (reducer
`operator.add`); every other field is overwritten and reset at the start of a turn
by `turn_input()`. A list with an append reducer would otherwise keep growing
across turns of the same thread.
"""

from __future__ import annotations

import operator
import uuid
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict


class EvidenceItem(TypedDict):
    chunk_id: str
    score: float
    section_path: list[str]
    page_start: int | None
    page_end: int | None
    safety_critical: bool
    content: str
    source_id: str
    collection: str


class AgentState(TypedDict, total=False):
    # across turns
    messages: Annotated[list[dict[str, str]], operator.add]  # {"role": "user"|"assistant", "content": ...}
    thread_language: str  # last detected language; kept for short answers without a signal ("20", "iptal")
    intake: dict[str, Any]  # lesson-plan intake across turns: {active, rounds, profile} — parsed fields only
    # this turn
    user_id: str | None
    # Loaded by the route through db_services before the graph runs (agents don't touch the DB):
    # {"health_consent": bool} — both consent scopes active for user_id.
    user_context: dict[str, Any]
    # The raw user text is NOT in the state: the checkpointer persists every step, and the raw
    # text may hold health details or PII. It reaches the two local nodes that need it
    # (input_guard, privacy_gate) through the per-turn runtime context (AgentContext.message).
    outbound_message: str  # what LLM nodes may use: PII masked, health words coded (src/privacy/egress.py)
    privacy: dict[str, Any]  # {personal_health, consented, conditions, red_flags, red_flag_labels, pii, blocked}
    language: str  # tr | en
    guard: dict[str, Any]  # {status, source, health_hint} — the matched text is not kept (it may be health text)
    intent: str
    personal_health_context: bool
    route_source: str  # llm | rules
    queries: list[str]
    retrieval_attempts: int
    evidence: list[EvidenceItem]
    sufficiency: dict[str, Any]  # {status, top_score, threshold, degraded}
    lesson: dict[str, Any]  # lesson plan of this turn: {plan, source, attempts, violations, profile, defaulted}
    safety: dict[str, Any]  # screener result: {mode, decisions, uncovered_conditions, practices, ...}
    draft: (
        dict[str, Any] | None
    )  # verified answer: {answerable, claims, missing_information, abstain_reason, model, usage}
    reply: str
    reply_kind: str  # answer | lesson_plan | question | abstain | emergency | refusal | fallback | general_mode | referral | error
    # The turn's output, built by composer: {reply, reply_kind, language, citations, abstain_reason,
    # model, removed_claims}. Routes read this; the other fields are diagnostics.
    result: dict[str, Any]
    trace: list[dict[str, Any]]  # [{node, ms}]
    errors: list[dict[str, str]]  # [{node, type, message}]


def turn_input(user_id: str | None = None, user_context: dict[str, Any] | None = None) -> AgentState:
    """Input for one turn: a reset of every per-turn field (the message itself goes in the context)."""
    return {
        "user_id": user_id,
        "user_context": user_context or {},
        "result": {},
        "outbound_message": "",
        "privacy": {},
        "language": "tr",
        "guard": {},
        "intent": "",
        "personal_health_context": False,
        "route_source": "",
        "queries": [],
        "retrieval_attempts": 0,
        "evidence": [],
        "sufficiency": {},
        "safety": {},
        "lesson": {},
        "draft": None,
        "reply": "",
        "reply_kind": "",
        "trace": [],
        "errors": [],
    }


@dataclass(frozen=True, slots=True)
class Source:
    """Chunk-like view of an EvidenceItem, for the answer prompt and the verifier."""

    chunk_id: uuid.UUID
    content: str
    section_path: list[str]
    page_start: int | None
    page_end: int | None
    safety_critical: bool


def as_sources(evidence: list[EvidenceItem]) -> list[Source]:
    return [
        Source(
            uuid.UUID(e["chunk_id"]),
            e["content"],
            e["section_path"],
            e["page_start"],
            e["page_end"],
            e["safety_critical"],
        )
        for e in evidence
    ]
