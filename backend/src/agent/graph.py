"""LangGraph flow for questions and answers (../../plan.md §2.1, Q&A subset).

    START -> input_guard -+-> emergency_responder ----------------------------+
                          +-> refusal_responder ------------------------------+
                          +-> consent_gate (personal health, no LLM call) ----+
                          +-> router -+-> fallback_responder -----------------+
                                      +-> consent_gate -> general_mode_responder
                                      +-> query_planner -> retriever -> evidence_grader
                                              ^                         |  |  |
                                              +--- insufficient, try 2 -+  |  +-> abstain_responder
                                                                           +-> answer_generator
    every responder / answer -> output_guard -> memory_writer -> END

Not here yet: profile_intake (interrupt), safety_screener, lesson_planner,
illustrator, an LLM-judge verifier. `consent_gate` is fail-closed: there is no
consent store yet, so personal health and lesson plans always get the general-mode
reply and no health data reaches the LLM.

Dependencies (DB sessions, models) come from the runtime context, not from the
state: the state is checkpointed and must stay plain data.
"""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.agent import planner, responders
from src.agent.router import route_with_llm
from src.agent.rules import check_input, detect_lang, mentions_personal_health, rule_route
from src.agent.state import AgentState, EvidenceItem, as_sources
from src.answers.service import generate_answer
from src.embeddings.base import EmbeddingProvider
from src.glossary.bridge import QueryBridge
from src.llm.base import LLMError, LLMProvider
from src.repositories.chunk_repo import ChunkFilters
from src.services.retrieval import retrieve

log = logging.getLogger(__name__)

# Calibrated on gold v0 + TR holdout vs router_v0 out-of-scope (eval/reports/*_grader_calibration.json):
# in-scope top-1 cosine >= 0.537 for 93/94 questions, out-of-scope <= 0.485 for 20/20.
EVIDENCE_THRESHOLD = 0.50
MAX_RETRIEVAL_ATTEMPTS = 2
N_SOURCES = 8
RECURSION_LIMIT = 25


@dataclass(slots=True)
class AgentContext:
    sessionmaker: async_sessionmaker[AsyncSession]
    llm: LLMProvider
    embedder: EmbeddingProvider | None = None
    bridge: QueryBridge | None = None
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


def _error(state: AgentState, node: str, exc: Exception) -> list[dict[str, str]]:
    log.warning("agent node %s failed: %s: %s", node, type(exc).__name__, exc)
    return [*state.get("errors", []), {"node": node, "type": type(exc).__name__, "message": str(exc)[:200]}]


def _reply(kind: str, key: str, state: AgentState) -> dict[str, Any]:
    return {"reply": responders.text(key, state.get("language", "tr")), "reply_kind": kind}


# --- nodes --------------------------------------------------------------------


@traced("input_guard")
async def input_guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    message = state["message"]
    update: dict[str, Any] = {"guard": asdict(check_input(message)), "language": detect_lang(message)}
    if update["guard"]["status"] == "ok" and mentions_personal_health(message):
        # Personal health text must not reach the LLM without consent (§8.8): route locally.
        intent, _ = rule_route(message, runtime.context.bridge)
        update |= {"intent": "lesson_plan" if intent == "lesson_plan" else "health_effect",
                   "personal_health_context": True, "route_source": "rules"}
    return update


@traced("router")
async def router(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        d = await route_with_llm(ctx.llm, state["message"], state.get("messages"))
        return {"intent": d.intent, "personal_health_context": d.personal_health_context,
                "language": d.language, "route_source": "llm"}
    except LLMError as exc:  # fall back to rules (§2.7): routing must not fail with the LLM
        intent, personal = rule_route(state["message"], ctx.bridge)
        return {"intent": intent, "personal_health_context": personal, "route_source": "rules",
                "errors": _error(state, "router", exc)}


@traced("consent_gate")
async def consent_gate(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    # No consent store yet (§8.8): fail closed.
    return {"consent": {"health_data": False, "reason": "consent_store_not_implemented"}}


@traced("query_planner")
async def query_planner(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    attempt = state.get("retrieval_attempts", 0) + 1
    if attempt == 1:
        return {"queries": planner.first_queries(state["message"], ctx.bridge), "retrieval_attempts": attempt}
    weak = [" > ".join(e["section_path"]) for e in state.get("evidence", [])]
    try:
        queries = await planner.rewrite_queries(ctx.llm, state["message"], weak)
    except LLMError as exc:
        return {"queries": [], "retrieval_attempts": attempt, "errors": _error(state, "query_planner", exc)}
    return {"queries": queries, "retrieval_attempts": attempt}


@traced("retriever")
async def retriever(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    # Embedding model off -> lexical only (§2.7); its scores are not cosine, so the grader is told.
    mode = "semantic" if ctx.embedder is not None else "lexical_any"
    best: dict[str, EvidenceItem] = {}
    async with ctx.sessionmaker() as session:
        for q in state.get("queries", []):
            hits = await retrieve(session, mode, q, ChunkFilters(), top_k=ctx.n_sources, embedder=ctx.embedder)
            for h in hits:
                cid = str(h.chunk.chunk_id)
                if cid not in best or h.score > best[cid]["score"]:
                    c = h.chunk
                    best[cid] = EvidenceItem(
                        chunk_id=cid, score=round(float(h.score), 4), section_path=list(c.section_path),
                        page_start=c.page_start, page_end=c.page_end, safety_critical=c.safety_critical,
                        content=c.content,
                    )
    evidence = sorted(best.values(), key=lambda e: -e["score"])[: ctx.n_sources]
    return {"evidence": evidence, "sufficiency": {"mode": mode}}


@traced("evidence_grader")
async def evidence_grader(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    evidence = state.get("evidence", [])
    mode = state.get("sufficiency", {}).get("mode", "semantic")
    top = evidence[0]["score"] if evidence else 0.0
    if mode != "semantic":  # degraded: no calibrated threshold for lexical scores
        status = "sufficient" if evidence else "insufficient"
    else:
        status = "sufficient" if top >= ctx.evidence_threshold else "insufficient"
    return {"sufficiency": {"status": status, "top_score": top, "threshold": ctx.evidence_threshold,
                            "mode": mode, "degraded": mode != "semantic"}}


@traced("answer_generator")
async def answer_generator(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        g = await generate_answer(ctx.llm, state["message"], as_sources(state["evidence"]))
    except LLMError as exc:
        return {**_reply("error", "error", state), "errors": _error(state, "answer_generator", exc)}
    draft = {
        "answerable": g.answerable,
        "claims": [{"text": c.text, "chunk_ids": [str(x) for x in c.chunk_ids]} for c in g.claims],
        "missing_information": g.missing_information, "abstain_reason": g.abstain_reason, "model": g.model,
        "usage": asdict(g.usage), "dropped_citations": g.dropped_citations, "dropped_claims": g.dropped_claims,
    }
    return {"draft": draft}


@traced("emergency_responder")
async def emergency_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    key = "self_harm" if state["guard"]["status"] == "self_harm" else "emergency"
    return _reply("emergency", key, state)


@traced("refusal_responder")
async def refusal_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("refusal", "refusal", state)


@traced("fallback_responder")
async def fallback_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("fallback", "chitchat" if state["intent"] == "chitchat" else "out_of_scope", state)


@traced("general_mode_responder")
async def general_mode_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("general_mode", "lesson_plan" if state["intent"] == "lesson_plan" else "personal_health", state)


@traced("abstain_responder")
async def abstain_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("abstain", "abstain", state)


@traced("output_guard")
async def output_guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    """Renders verified claims with citations. Fixed replies pass through unchanged.
    Forbidden-phrase checks and the approved warning catalog come with the safety layer (§8.4)."""
    if state.get("reply"):
        return {}
    draft = state.get("draft")
    lang = state.get("language", "tr")
    if not draft or not draft["claims"]:
        reply = responders.text("abstain", lang)
        if draft and draft.get("missing_information"):
            reply += f" {responders.text('partial', lang)} {draft['missing_information']}"
        return {"reply": reply, "reply_kind": "abstain"}
    md, _ = responders.render_answer(draft, state["evidence"], lang)
    return {"reply": md, "reply_kind": "answer"}


@traced("memory_writer")
async def memory_writer(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    # Short-term memory only (this thread). Long-term profile memory needs consent (§2.8).
    # Emergency and consent-gated turns are not stored verbatim: the history is sent to the
    # LLM router on later turns, and personal health text must not reach it without consent.
    user = "[redacted]" if state.get("reply_kind") in ("emergency", "general_mode") else state["message"]
    return {"messages": [{"role": "user", "content": user}, {"role": "assistant", "content": state["reply"]}]}


# --- edges ----------------------------------------------------------------------


def after_guard(state: AgentState) -> str:
    status = state["guard"]["status"]
    if status in ("emergency", "self_harm"):
        return "emergency_responder"
    if status == "injection":
        return "refusal_responder"
    if state.get("personal_health_context"):
        return "consent_gate"
    return "router"


def after_router(state: AgentState) -> str:
    intent = state["intent"]
    if intent in ("chitchat", "out_of_scope"):
        return "fallback_responder"
    if intent == "lesson_plan" or (intent == "health_effect" and state.get("personal_health_context")):
        return "consent_gate"
    return "query_planner"


def after_grader(state: AgentState, runtime: Runtime[AgentContext]) -> str:
    if state["sufficiency"]["status"] == "sufficient":
        return "answer_generator"
    if state.get("retrieval_attempts", 0) < runtime.context.max_retrieval_attempts:
        return "query_planner"
    return "abstain_responder"


def build_graph() -> StateGraph:
    g = StateGraph(AgentState, context_schema=AgentContext)
    for fn in (input_guard, router, consent_gate, query_planner, retriever, evidence_grader, answer_generator,
               emergency_responder, refusal_responder, fallback_responder, general_mode_responder,
               abstain_responder, output_guard, memory_writer):
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", after_guard,
                            ["emergency_responder", "refusal_responder", "consent_gate", "router"])
    g.add_conditional_edges("router", after_router, ["fallback_responder", "consent_gate", "query_planner"])
    g.add_edge("consent_gate", "general_mode_responder")
    g.add_edge("query_planner", "retriever")
    g.add_edge("retriever", "evidence_grader")
    g.add_conditional_edges("evidence_grader", after_grader, ["answer_generator", "query_planner", "abstain_responder"])
    for n in ("emergency_responder", "refusal_responder", "fallback_responder", "general_mode_responder",
              "abstain_responder", "answer_generator"):
        g.add_edge(n, "output_guard")
    g.add_edge("output_guard", "memory_writer")
    g.add_edge("memory_writer", END)
    return g
