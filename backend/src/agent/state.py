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


class AgentState(TypedDict, total=False):
    # across turns
    messages: Annotated[list[dict[str, str]], operator.add]  # {"role": "user"|"assistant", "content": ...}
    # this turn
    message: str
    language: str  # tr | en
    guard: dict[str, Any]  # {status, matched}
    intent: str
    personal_health_context: bool
    route_source: str  # llm | rules
    consent: dict[str, Any]
    queries: list[str]
    retrieval_attempts: int
    evidence: list[EvidenceItem]
    sufficiency: dict[str, Any]  # {status, top_score, threshold, degraded}
    draft: dict[str, Any] | None  # verified answer: {answerable, claims, missing_information, abstain_reason, model, usage}
    reply: str
    reply_kind: str  # answer | abstain | emergency | refusal | fallback | general_mode | error
    trace: list[dict[str, Any]]  # [{node, ms}]
    errors: list[dict[str, str]]  # [{node, type, message}]


def turn_input(message: str) -> AgentState:
    """Input for one turn: the new message plus a reset of every per-turn field."""
    return {
        "message": message, "language": "tr", "guard": {}, "intent": "", "personal_health_context": False,
        "route_source": "", "consent": {}, "queries": [], "retrieval_attempts": 0, "evidence": [],
        "sufficiency": {}, "draft": None, "reply": "", "reply_kind": "", "trace": [], "errors": [],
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
        Source(uuid.UUID(e["chunk_id"]), e["content"], e["section_path"], e["page_start"], e["page_end"],
               e["safety_critical"])
        for e in evidence
    ]
