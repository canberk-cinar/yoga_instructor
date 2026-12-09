"""QA: grounded answers from the corpus (../../plan.md §5, §7).

    query_planner -> retriever -> evidence_grader -> [safety_screener] -> answer_generator
          ^                            |
          +--- insufficient, try 2 ----+  (then composer.abstain_responder)

- query_planner: attempt 1 is deterministic (question + glossary expansion, the best measured
  setup); attempt 2 asks the fast model for English search queries.
- retriever: the context's `retrieve` port (db_services, bound in src/composition.py).
- evidence_grader: top-1 cosine against a calibrated threshold.
- answer_generator: one strong-tier call returning claims with source ids; a deterministic
  verifier drops invented citations and unsupported claims. Faithfulness (is a claim true to
  its source?) needs a judge model and is measured offline (scripts/eval_answers.py).

`answer_from_sources` is also used by POST /answer and the answer eval.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from html import escape
from typing import Any, Protocol

from langgraph.runtime import Runtime

from src.agents.shared.llm_client import LLMError, LLMProvider, LLMRefusalError, LLMUsage, Tier
from src.agents.shared.prompt_loader import get_agent_dir, load_prompts
from src.agents.shared.runtime import AgentContext, lang_of, node_error, traced
from src.agents.shared.schemas import GroundedAnswer, QueryRewrite
from src.agents.state import AgentState, EvidenceItem, as_sources
from src.services.glossary.bridge import QueryBridge
from src.services.retrieval import prepare_query
from src.shared.coaches import Coach, get_coach
from src.shared.errors import ServiceUnavailableError

_AGENT_DIR = get_agent_dir(__file__)
RETRIEVAL_MODE = "semantic"  # best measured mode (ADR 0002)
DEFAULT_SOURCES = 8


# --- prompt building -----------------------------------------------------------------
# Sources get short ids (S1, S2, ...) instead of UUIDs: shorter, and the model copies them
# more reliably; the verifier maps them back to chunk ids. The system prompt is static (cached
# by the provider); everything per question goes in the user message.


class SourceLike(Protocol):
    """A chunk row or the agent's evidence view: anything with these attributes."""

    chunk_id: object
    content: str
    section_path: list[str]
    page_start: int | None
    page_end: int | None


def source_id(i: int) -> str:
    return f"S{i + 1}"


def format_sources(chunks: list[SourceLike]) -> str:
    parts = []
    for i, c in enumerate(chunks):
        pages = f"{c.page_start}-{c.page_end}" if c.page_end and c.page_end != c.page_start else f"{c.page_start}"
        path = " > ".join(c.section_path)
        parts.append(
            f'<source id="{source_id(i)}" path="{escape(path)}" pages="{pages}">\n{escape(c.content)}\n</source>'
        )
    return "\n".join(parts)


def build_user_message(question: str, chunks: list[SourceLike]) -> str:
    return f"<sources>\n{format_sources(chunks)}\n</sources>\n\n<question>\n{escape(question)}\n</question>"


# --- answer generation + verification ----------------------------------------------------


@dataclass(slots=True, frozen=True)
class VerifiedClaim:
    text: str
    chunk_ids: list[uuid.UUID]


@dataclass(slots=True)
class AnswerView:
    question: str
    answerable: bool
    claims: list[VerifiedClaim]
    sources: list  # chunk-like objects given to the model, in S1..Sn order
    missing_information: str | None = None
    abstain_reason: str | None = None  # no_sources | model_abstained | no_supported_claims | refused
    model: str | None = None
    usage: LLMUsage = field(default_factory=LLMUsage)
    dropped_citations: int = 0
    dropped_claims: int = 0
    expanded_query: str | None = None
    took_ms: float = 0.0

    @property
    def cited_chunk_ids(self) -> list[uuid.UUID]:
        return list(dict.fromkeys(cid for c in self.claims for cid in c.chunk_ids))

    @property
    def cites_safety_content(self) -> bool:
        """True when a cited chunk is safety-critical (Cautions / Obstacles): the later
        safety layer must review these answers before they reach end users."""
        cited = set(self.cited_chunk_ids)
        return any(c.safety_critical for c in self.sources if c.chunk_id in cited)


def verify(answer: GroundedAnswer, sources: list) -> tuple[list[VerifiedClaim], int, int]:
    """Map S-ids to chunk ids; drop invented citations and unsupported claims.
    Returns (claims, dropped_citations, dropped_claims)."""
    id_map = {source_id(i): c.chunk_id for i, c in enumerate(sources)}
    claims: list[VerifiedClaim] = []
    dropped_citations = dropped_claims = 0
    for claim in answer.claims:
        valid = [id_map[s.strip()] for s in claim.source_ids if s.strip() in id_map]
        dropped_citations += len(claim.source_ids) - len(valid)
        if not valid or not claim.text.strip():
            dropped_claims += 1
            continue
        claims.append(VerifiedClaim(claim.text.strip(), list(dict.fromkeys(valid))))
    return claims, dropped_citations, dropped_claims


@dataclass(slots=True)
class GeneratedAnswer:
    """Verified model output for a fixed set of sources (shared by /answer and the agent)."""

    answerable: bool
    claims: list[VerifiedClaim]
    missing_information: str | None
    abstain_reason: str | None
    model: str | None
    usage: LLMUsage
    dropped_citations: int = 0
    dropped_claims: int = 0


async def generate_answer(
    llm: LLMProvider, question: str, sources: list, coach: Coach | None = None
) -> GeneratedAnswer:
    """One strong-tier call + deterministic verification. Raises LLMError except refusals,
    which become an abstention. `sources` are chunk-like (chunk_id, content, section_path, pages)."""
    try:
        result = await llm.generate_structured(
            tier=Tier.strong,
            system=answer_prompt(coach or get_coach(None)),
            user=build_user_message(question, sources),
            schema=GroundedAnswer,
        )
    except LLMRefusalError:
        return GeneratedAnswer(False, [], None, "refused", None, LLMUsage())
    claims, dropped_citations, dropped_claims = verify(result.parsed, sources)
    reason: str | None
    if not claims:
        reason = "no_supported_claims" if result.parsed.answerable else "model_abstained"
        answerable = False
    else:
        # Partial answers keep their supported claims but stay flagged as not fully answerable.
        answerable = result.parsed.answerable
        reason = None if answerable else "model_abstained"
    return GeneratedAnswer(
        answerable,
        claims,
        result.parsed.missing_information,
        reason,
        result.model,
        result.usage,
        dropped_citations,
        dropped_claims,
    )


def answer_prompt(coach: Coach) -> str:
    """The shared grounding rules behind the coach's own first paragraph."""
    prompt = load_prompts(_AGENT_DIR)["answer_system_prompt"]
    _, rules = prompt.split("\n\nHow to answer:", 1)
    return f"{coach.intro()}\n\nHow to answer:{rules}"


async def answer_from_sources(
    llm: LLMProvider | None,
    question: str,
    sources: list,
    *,
    expanded_query: str | None = None,
) -> AnswerView:
    """Answer `question` from already retrieved `sources` (no sources -> abstain, no LLM call)."""
    if llm is None:
        raise ServiceUnavailableError("Answering is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    started = time.perf_counter()
    view = AnswerView(question=question, answerable=False, claims=[], sources=sources, expanded_query=expanded_query)
    if not sources:
        view.abstain_reason = "no_sources"
    else:
        g = await generate_answer(llm, question, sources)
        view.answerable, view.claims, view.abstain_reason = g.answerable, g.claims, g.abstain_reason
        view.missing_information, view.model, view.usage = g.missing_information, g.model, g.usage
        view.dropped_citations, view.dropped_claims = g.dropped_citations, g.dropped_claims
    view.took_ms = round((time.perf_counter() - started) * 1000, 1)
    return view


# --- query planning ------------------------------------------------------------------------


def first_queries(question: str, bridge: QueryBridge | None) -> list[str]:
    query, _ = prepare_query(question, RETRIEVAL_MODE, bridge)
    return [query]


async def rewrite_queries(llm: LLMProvider, question: str, weak_sections: list[str]) -> list[str]:
    seen = "\n".join(f"- {escape(s)}" for s in weak_sections[:5])
    user = f"<weak_matches>\n{seen}\n</weak_matches>\n\n<question>\n{escape(question)}\n</question>"
    result = await llm.generate_structured(
        tier=Tier.fast,
        system=load_prompts(_AGENT_DIR)["rewrite_system_prompt"],
        user=user,
        schema=QueryRewrite,
        max_tokens=512,
    )
    return [q.strip() for q in result.parsed.queries if q.strip()][:3]


# --- nodes ------------------------------------------------------------------------------


@traced("query_planner")
async def query_planner(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    attempt = state.get("retrieval_attempts", 0) + 1
    if attempt == 1:
        return {"queries": first_queries(state["outbound_message"], ctx.bridge), "retrieval_attempts": attempt}
    weak = [" > ".join(e["section_path"]) for e in state.get("evidence", [])]
    try:
        queries = await rewrite_queries(ctx.llm, state["outbound_message"], weak)
    except LLMError as exc:
        return {"queries": [], "retrieval_attempts": attempt, "errors": node_error(state, "query_planner", exc)}
    return {"queries": queries, "retrieval_attempts": attempt}


@traced("retriever")
async def retriever(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    # Embedding model off -> lexical only (§2.7); its scores are not cosine, so the grader is told.
    mode = "semantic" if ctx.embedder is not None else "lexical_any"
    queries = state.get("queries", [])
    hits = await ctx.retrieve(queries, mode=mode, top_k=ctx.n_sources, domain=ctx.coach.domain) if queries else []
    evidence = [
        EvidenceItem(
            chunk_id=str(h.chunk.chunk_id),
            score=round(float(h.score), 4),
            section_path=list(h.chunk.section_path),
            page_start=h.chunk.page_start,
            page_end=h.chunk.page_end,
            safety_critical=h.chunk.safety_critical,
            content=h.chunk.content,
            source_id=h.chunk.source_id,
            collection=h.chunk.collection.value,
        )
        for h in hits
    ]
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
    return {
        "sufficiency": {
            "status": status,
            "top_score": top,
            "threshold": ctx.evidence_threshold,
            "mode": mode,
            "degraded": mode != "semantic",
        }
    }


@traced("answer_generator")
async def answer_generator(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        g = await generate_answer(ctx.llm, state["outbound_message"], as_sources(state["evidence"]), ctx.coach)
    except LLMError as exc:
        return {
            "reply": load_prompts(_AGENT_DIR, lang_of(state))["error"],
            "reply_kind": "error",
            "errors": node_error(state, "answer_generator", exc),
        }
    draft = {
        "answerable": g.answerable,
        "claims": [{"text": c.text, "chunk_ids": [str(x) for x in c.chunk_ids]} for c in g.claims],
        "missing_information": g.missing_information,
        "abstain_reason": g.abstain_reason,
        "model": g.model,
        "usage": asdict(g.usage),
        "dropped_citations": g.dropped_citations,
        "dropped_claims": g.dropped_claims,
    }
    return {"draft": draft}
