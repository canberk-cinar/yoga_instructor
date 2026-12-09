"""What every node gets besides the state: the runtime context and small helpers.

The context carries components loaded once at startup (models, glossary, safety data,
practice catalog) and the per-turn raw message. It is never checkpointed — the state is,
and must stay plain data without the raw message (it may hold health details or PII).
"""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from langgraph.runtime import Runtime

from src.agents.shared.llm_client import LLMProvider
from src.agents.state import AgentState
from src.services.embedding.base import EmbeddingProvider
from src.services.glossary.bridge import QueryBridge
from src.services.lessons.catalog import Practice
from src.services.privacy.conditions import ConditionCoder
from src.services.safety.runtime import SafetyData
from src.services.safety.semantic import SemanticGuard
from src.shared.coaches import COACHES, DEFAULT_COACH, Coach

log = logging.getLogger(__name__)

# Calibrated on gold v0 + TR holdout vs router_v0 out-of-scope (eval/reports/*_grader_calibration.json):
# in-scope top-1 cosine >= 0.537 for 93/94 questions, out-of-scope <= 0.485 for 20/20.
EVIDENCE_THRESHOLD = 0.50
MAX_RETRIEVAL_ATTEMPTS = 2
N_SOURCES = 8


@dataclass(slots=True)
class AgentContext:
    # The one database port: the corrective retrieval loop runs inside the graph, so the route
    # cannot load the evidence up front. Implemented in db_services, bound in src/composition.py.
    # retrieve(queries, mode=..., top_k=...) -> hits with .chunk and .score
    retrieve: Callable[..., Awaitable[list[Any]]]
    llm: LLMProvider
    embedder: EmbeddingProvider | None = None
    bridge: QueryBridge | None = None
    coder: ConditionCoder | None = None  # None -> every personal health message is blocked (fail-closed)
    safety: SafetyData | None = None  # None -> personal health questions are not answered (fail-closed)
    lessons: dict[str, Practice] | None = None  # practice catalog; None -> no lesson plans (fail-closed)
    semantic: SemanticGuard | None = None  # second safety layer; None (no embedder) -> rules only
    coach: Coach = COACHES[DEFAULT_COACH]  # set per call by ChatAgent.run: scopes sources, features and replies
    message: str = ""  # this turn's raw text; set per call by ChatAgent.run, never checkpointed
    evidence_threshold: float = EVIDENCE_THRESHOLD
    max_retrieval_attempts: int = MAX_RETRIEVAL_ATTEMPTS
    n_sources: int = N_SOURCES


Node = Callable[[AgentState, Runtime[AgentContext]], Awaitable[dict[str, Any]]]


def traced(name: str) -> Callable[[Node], Node]:
    """Record per-node latency in `trace` (overwrite field: nodes run one after another)."""

    def deco(fn: Node) -> Node:
        @functools.wraps(fn)
        async def wrapped(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
            t0 = time.perf_counter()
            update = await fn(state, runtime) or {}
            entry = {"node": name, "ms": round((time.perf_counter() - t0) * 1000, 1)}
            update["trace"] = [*state.get("trace", []), entry]
            return update

        return wrapped

    return deco


def node_error(state: AgentState, node: str, exc: Exception) -> list[dict[str, str]]:
    """The state's error list plus this one (logged without message text: it may hold health data)."""
    log.warning("agent node %s failed: %s", node, type(exc).__name__)
    return [*state.get("errors", []), {"node": node, "type": type(exc).__name__, "message": str(exc)[:200]}]


def lang_of(state: AgentState) -> str:
    return state.get("language", "tr")
