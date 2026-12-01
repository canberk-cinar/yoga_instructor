"""LangGraph flow for questions and answers (../../plan.md §2.1, Q&A subset).

    START -> input_guard -+-> emergency_responder / refusal_responder --------------------+
                          +-> privacy_gate -+-> general_mode_responder (blocked) ---------+
                                            +-> referral_responder (red flag) ------------+
                                            +-> router -+-> fallback_responder -----------+
                                                        +-> general_mode_responder -------+
                                                        +-> query_planner -> retriever -> evidence_grader
                                                                ^                       |   |   |
                                                                +-- insufficient, try 2 +   |   +-> abstain_responder
                                                                                            +-> [safety_screener] -> answer_generator
    safety_screener runs only for consented personal-health questions; refer -> referral_responder,
    failure -> fixed reply (fail-closed).
    every responder / answer -> output_guard -> memory_writer -> END

`privacy_gate` decides what of the message may leave the system (src/privacy/egress.py):
PII masked; personal health needs both consents (read from the DB, fail-closed) and is
then coded; uncoded health details block the turn. LLM nodes only ever read
`outbound_message`, never `message`.

Not here yet: profile_intake (interrupt), safety_screener, lesson_planner,
illustrator, an LLM-judge verifier.

Dependencies (DB sessions, models) come from the runtime context, not from the
state: the state is checkpointed and must stay plain data.
"""

from __future__ import annotations

import functools
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.agent import planner, responders
from src.lessons import profile as intake_rules
from src.lessons.catalog import Practice, safe_pool
from src.lessons.plan import LessonPlanDraft, render as render_plan
from src.lessons.service import plan_lesson
from src.agent.router import route_with_llm
from src.agent.rules import check_input, detect_lang, rule_route
from src.agent.state import AgentState, EvidenceItem, as_sources
from src.answers.service import generate_answer
from src.embeddings.base import EmbeddingProvider
from src.glossary.bridge import QueryBridge, normalize
from src.llm.base import LLMError, LLMProvider
from src.privacy import consent as consent_repo
from src.privacy.conditions import ConditionCoder
from src.privacy.egress import prepare_outbound
from src.safety.output_guard import filter_claims, forbidden_kind
from src.safety.runtime import SafetyData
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
    coder: ConditionCoder | None = None  # None -> every personal health message is blocked (fail-closed)
    safety: SafetyData | None = None  # None -> personal health questions are not answered (fail-closed)
    lessons: dict[str, Practice] | None = None  # practice catalog; None -> no lesson plans (fail-closed)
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


def _error(state: AgentState, node: str, exc: Exception) -> list[dict[str, str]]:
    log.warning("agent node %s failed: %s: %s", node, type(exc).__name__, exc)
    return [*state.get("errors", []), {"node": node, "type": type(exc).__name__, "message": str(exc)[:200]}]


def _reply(kind: str, key: str, state: AgentState) -> dict[str, Any]:
    return {"reply": responders.text(key, state.get("language", "tr")), "reply_kind": kind}


# --- nodes --------------------------------------------------------------------


@traced("input_guard")
async def input_guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    message = runtime.context.message
    lang = detect_lang(message, state.get("thread_language"))
    return {"guard": {"status": check_input(message).status}, "language": lang, "thread_language": lang}


@traced("privacy_gate")
async def privacy_gate(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    message, user_id = ctx.message, state.get("user_id")
    out = prepare_outbound(message, ctx.coder, health_consent=False)
    consented, errors = False, state.get("errors", [])
    if out.blocked == "consent_required" and user_id:
        try:
            async with ctx.sessionmaker() as session:
                consented = await consent_repo.has_health_consent(session, uuid.UUID(user_id))
        except Exception as exc:  # consent unreadable -> treat as absent (§8.8 item 5)
            errors = _error(state, "privacy_gate", exc)
        if consented:
            out = prepare_outbound(message, ctx.coder, health_consent=True)
    labels = [ctx.coder.by_code[c] for c in out.red_flags] if ctx.coder else []
    update: dict[str, Any] = {
        "outbound_message": out.text,
        "privacy": {"personal_health": out.personal_health, "consented": consented, "conditions": out.conditions,
                    "red_flags": out.red_flags, "red_flag_labels": {"tr": [c.tr_label for c in labels],
                                                                    "en": [c.en_label for c in labels]},
                    "pii": out.pii, "blocked": out.blocked},
        "errors": errors,
    }
    if out.personal_health:
        # Routed locally: the message (or its coded form) is not needed by an LLM to pick the branch.
        intent, _ = rule_route(message, ctx.bridge)
        update |= {"intent": "lesson_plan" if intent == "lesson_plan" else "health_effect",
                   "personal_health_context": True, "route_source": "rules"}
    return update


@traced("router")
async def router(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        d = await route_with_llm(ctx.llm, state["outbound_message"], state.get("messages"))
        # `language` stays from input_guard (raw message, local): the router only sees the outbound form.
        return {"intent": d.intent, "personal_health_context": d.personal_health_context, "route_source": "llm"}
    except LLMError as exc:  # fall back to rules (§2.7): routing must not fail with the LLM
        intent, personal = rule_route(state["outbound_message"], ctx.bridge)
        return {"intent": intent, "personal_health_context": personal, "route_source": "rules",
                "errors": _error(state, "router", exc)}


@traced("query_planner")
async def query_planner(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    attempt = state.get("retrieval_attempts", 0) + 1
    if attempt == 1:
        return {"queries": planner.first_queries(state["outbound_message"], ctx.bridge), "retrieval_attempts": attempt}
    weak = [" > ".join(e["section_path"]) for e in state.get("evidence", [])]
    try:
        queries = await planner.rewrite_queries(ctx.llm, state["outbound_message"], weak)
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


@traced("safety_screener")
async def safety_screener(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    """Personal health (consented) only: screen the poses the question names against the
    user's coded conditions. Deterministic; any failure is fail-closed (§2.7)."""
    ctx = runtime.context
    try:
        if ctx.safety is None:
            raise RuntimeError("safety data not loaded")
        matches = ctx.bridge.match(state["outbound_message"]) if ctx.bridge else []
        poses = [m.term.term_id for m in matches if m.term.category == "asana"]
        result = ctx.safety.screen(state["privacy"]["conditions"], poses)
    except Exception as exc:
        return {"safety": {"status": "error"}, **_reply("error", "safety_unavailable", state),
                "errors": _error(state, "safety_screener", exc)}
    return {"safety": {"status": "ok", "practices": poses, **result.to_dict()}}


_CANCEL = {"iptal", "vazgec", "vazgectim", "bosver", "cancel", "stop", "nevermind"}


@traced("profile_intake")
async def profile_intake(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    """Collect duration / level / goal / health over at most 2 question rounds (§2.4).
    Deterministic and local: the message is parsed here, only parsed fields are kept."""
    ctx = runtime.context
    lang = state.get("language", "tr")
    intake = state.get("intake") or {}
    if intake.get("active") and normalize(ctx.message).strip(" .!") in _CANCEL:
        return {**_reply("question", "intake_cancelled", state), "intake": {}}
    profile = {**intake.get("profile", {}), **intake_rules.extract(ctx.message)}
    if state.get("privacy", {}).get("personal_health") or intake.get("profile", {}).get("health") == "reported":
        profile["health"] = "reported"  # sticky: a later "yok" does not undo it
    if profile.get("health") == "reported":
        return {**_reply("general_mode", "lesson_health_closed", state), "intake": {}}
    rounds = intake.get("rounds", 0)
    missing = intake_rules.missing(profile)
    if missing and rounds < intake_rules.MAX_ROUNDS:
        text = responders.text("intake_intro", lang) + "\n" + intake_rules.questions(missing, lang)
        return {"reply": text, "reply_kind": "question",
                "intake": {"active": True, "rounds": rounds + 1, "profile": profile}}
    if "health" in missing:  # never defaulted
        return {**_reply("general_mode", "lesson_health_unknown", state), "intake": {}}
    profile, defaulted = intake_rules.apply_defaults(profile)
    return {"intake": {}, "lesson": {"profile": profile, "defaulted": defaulted}}


@traced("lesson_planner")
async def lesson_planner(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    lesson = state["lesson"]
    try:
        if not ctx.lessons:
            raise RuntimeError("practice catalog not loaded")
        pool = safe_pool(ctx.lessons, lesson["profile"]["level"])
        result = await plan_lesson(ctx.llm, lesson["profile"], pool, state.get("language", "tr"))
    except Exception as exc:  # fail closed: no plan rather than an unchecked one
        return {**_reply("error", "lesson_plan", state), "errors": _error(state, "lesson_planner", exc)}
    return {"lesson": {**lesson, "plan": result.plan.model_dump(), "source": result.source,
                       "attempts": result.attempts, "violations": result.violations, "model": result.model}}


@traced("answer_generator")
async def answer_generator(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        g = await generate_answer(ctx.llm, state["outbound_message"], as_sources(state["evidence"]))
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
    return {**_reply("emergency", key, state), "intake": {}}


@traced("refusal_responder")
async def refusal_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("refusal", "refusal", state)


@traced("fallback_responder")
async def fallback_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("fallback", "chitchat" if state["intent"] == "chitchat" else "out_of_scope", state)


@traced("general_mode_responder")
async def general_mode_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    blocked = state.get("privacy", {}).get("blocked")
    if blocked == "uncoded_health":
        key = "uncoded_health"
    elif state["intent"] == "lesson_plan":
        key = "lesson_plan"
    else:
        key = "personal_health"
    return _reply("general_mode", key, state)


@traced("referral_responder")
async def referral_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    lang = state.get("language", "tr")
    labels = list(state["privacy"]["red_flag_labels"].get(lang, []))
    if not labels:  # referred by a rule of the safety engine, not by a red flag
        coder = runtime.context.coder
        codes = {r["condition"] for d in (state.get("safety") or {}).get("decisions", {}).values()
                 if d["action"] == "refer" for r in d["reasons"] if r["action"] == "refer"}
        labels = [(coder.by_code[c].tr_label if lang == "tr" else coder.by_code[c].en_label)
                  if coder and c in coder.by_code else c for c in sorted(codes)]
    return {"reply": responders.text("referral", lang).format(conditions=", ".join(labels)), "reply_kind": "referral",
            "intake": {}}


@traced("abstain_responder")
async def abstain_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return _reply("abstain", "abstain", state)


@traced("output_guard")
async def output_guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    """Checks and renders verified claims (§8.4). Fixed replies pass through unchanged.

    1. Claims with treatment promises, diagnoses or medication advice are removed.
    2. Claims naming a practice the screener excluded are kept only with a safety citation.
    3. Screener decisions are put in front of the answer; health answers get a medical note."""
    if state.get("reply"):
        return {}
    ctx = runtime.context
    if (state.get("lesson") or {}).get("plan"):
        return _render_lesson(state, ctx)
    draft = state.get("draft")
    lang = state.get("language", "tr")
    safety = state.get("safety") or {}
    decisions = safety.get("decisions", {})
    excluded = {t for t, d in decisions.items() if d["action"] in ("exclude", "refer")}
    if draft and draft["claims"]:
        kept, removed = filter_claims(draft["claims"], state["evidence"], excluded, ctx.bridge)
        draft = {**draft, "claims": kept, "removed_claims": removed}
    if not draft or not draft["claims"]:
        reply = responders.text("abstain", lang)
        if draft and draft.get("missing_information"):
            reply += f" {responders.text('partial', lang)} {draft['missing_information']}"
        return {"reply": reply, "reply_kind": "abstain", "draft": draft}
    md, _ = responders.render_answer(draft, state["evidence"], lang)
    notes = _safety_notes(safety, lang, ctx.safety)
    if notes:
        md = "\n".join(notes) + "\n\n" + md
    if state.get("privacy", {}).get("personal_health"):
        md += f"\n\n{responders.text('general_info', lang)}"
    elif state.get("intent") == "health_effect":
        md += f"\n\n{responders.text('medical_note', lang)}"
    return {"reply": md, "reply_kind": "answer", "draft": draft}


def _render_lesson(state: AgentState, ctx: AgentContext) -> dict[str, Any]:
    lesson, lang = state["lesson"], state.get("language", "tr")
    plan = LessonPlanDraft.model_validate(lesson["plan"])
    if forbidden_kind(plan.title):  # the only free text from the model
        plan.title = "Yoga dersi" if lang == "tr" else "Yoga class"
    pool = safe_pool(ctx.lessons, lesson["profile"]["level"])
    md, citations = render_plan(plan, lesson["profile"], pool, lang, lesson["defaulted"])
    md += f"\n\n{responders.text('lesson_safe_mode', lang)}\n\n{responders.text('medical_note', lang)}"
    return {"reply": md, "reply_kind": "lesson_plan", "lesson": {**lesson, "citations": citations}}


def _safety_notes(safety: dict[str, Any], lang: str, data: SafetyData | None) -> list[str]:
    if safety.get("status") != "ok":
        return []
    name = (lambda t: data.name(t, lang)) if data else (lambda t: t)
    notes = []
    for action in ("exclude", "modify", "caution"):
        poses = [name(t) for t, d in safety["decisions"].items() if d["action"] == action]
        if poses:
            notes.append(responders.text(f"safety_{action}", lang).format(poses=", ".join(poses)))
    if safety.get("mode") == "conservative" and not safety.get("practices"):
        notes.append(responders.text("safety_conservative", lang))
    if notes and safety.get("use_pending"):
        notes.append(responders.text("safety_draft", lang))
    return notes


@traced("memory_writer")
async def memory_writer(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    # Short-term memory only (this thread). Long-term profile memory needs consent (§2.8).
    # Only the outbound form is kept: the router sends history to the LLM on later turns.
    kind = state.get("reply_kind")
    user = "[redacted]" if kind in ("emergency", "general_mode", "referral") else state.get("outbound_message") or "[redacted]"
    return {"messages": [{"role": "user", "content": user}, {"role": "assistant", "content": state["reply"]}]}


# --- edges ----------------------------------------------------------------------


def after_guard(state: AgentState) -> str:
    status = state["guard"]["status"]
    if status in ("emergency", "self_harm"):
        return "emergency_responder"
    if status == "injection":
        return "refusal_responder"
    return "privacy_gate"


def after_privacy(state: AgentState) -> str:
    p = state["privacy"]
    if p["personal_health"] and p["red_flags"]:
        return "referral_responder"  # local reply, nothing leaves the system, consent or not
    # An open intake takes the answer locally (no router): health answers never reach an LLM.
    if (state.get("intake") or {}).get("active") or state.get("intent") == "lesson_plan":
        return "profile_intake"
    if p["blocked"]:
        return "general_mode_responder"
    return "router"


def after_intake(state: AgentState) -> str:
    return "lesson_planner" if (state.get("lesson") or {}).get("profile") else "output_guard"


def after_router(state: AgentState) -> str:
    intent = state["intent"]
    if intent in ("chitchat", "out_of_scope"):
        return "fallback_responder"
    if intent == "lesson_plan":
        return "profile_intake"
    # The LLM saw personal health the keyword rules missed: answer only with consent.
    if intent == "health_effect" and state.get("personal_health_context") and not state["privacy"].get("consented"):
        return "general_mode_responder"
    return "query_planner"


def after_grader(state: AgentState, runtime: Runtime[AgentContext]) -> str:
    if state["sufficiency"]["status"] == "sufficient":
        return "safety_screener" if state["privacy"].get("personal_health") else "answer_generator"
    if state.get("retrieval_attempts", 0) < runtime.context.max_retrieval_attempts:
        return "query_planner"
    return "abstain_responder"


def after_safety(state: AgentState) -> str:
    safety = state["safety"]
    if safety.get("status") != "ok":
        return "output_guard"  # fail-closed reply already set
    if any(d["action"] == "refer" for d in safety["decisions"].values()):
        return "referral_responder"
    return "answer_generator"


def build_graph() -> StateGraph:
    g = StateGraph(AgentState, context_schema=AgentContext)
    for fn in (input_guard, privacy_gate, router, query_planner, retriever, evidence_grader, safety_screener,
               answer_generator, profile_intake, lesson_planner,
               emergency_responder, refusal_responder, fallback_responder, general_mode_responder,
               referral_responder, abstain_responder, output_guard, memory_writer):
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", after_guard, ["emergency_responder", "refusal_responder", "privacy_gate"])
    g.add_conditional_edges("privacy_gate", after_privacy,
                            ["referral_responder", "profile_intake", "general_mode_responder", "router"])
    g.add_conditional_edges("router", after_router,
                            ["fallback_responder", "profile_intake", "general_mode_responder", "query_planner"])
    g.add_conditional_edges("profile_intake", after_intake, ["lesson_planner", "output_guard"])
    g.add_edge("lesson_planner", "output_guard")
    g.add_edge("query_planner", "retriever")
    g.add_edge("retriever", "evidence_grader")
    g.add_conditional_edges("evidence_grader", after_grader,
                            ["safety_screener", "answer_generator", "query_planner", "abstain_responder"])
    g.add_conditional_edges("safety_screener", after_safety, ["referral_responder", "answer_generator", "output_guard"])
    for n in ("emergency_responder", "refusal_responder", "fallback_responder", "general_mode_responder",
              "referral_responder", "abstain_responder", "answer_generator"):
        g.add_edge(n, "output_guard")
    g.add_edge("output_guard", "memory_writer")
    g.add_edge("memory_writer", END)
    return g
