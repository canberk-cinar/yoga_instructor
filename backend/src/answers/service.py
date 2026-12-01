"""Grounded question answering: retrieve -> prompt -> LLM -> verify citations.

The verifier is deterministic and runs after every LLM call:
- a cited source id that was not in the context is removed (invented citation);
- a claim left without any valid citation is removed (unsupported claim);
- if nothing is left, the answer becomes "not answerable" whatever the model said.
It cannot check that a claim is *true to* its source (faithfulness); that needs a
judge model and is measured offline (src/eval/answer_eval.py).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from src.answers.prompt import SYSTEM_PROMPT, GroundedAnswer, build_user_message, source_id
from src.core.errors import ServiceUnavailableError
from src.database.models import Chunk
from src.embeddings.base import EmbeddingProvider
from src.glossary.bridge import QueryBridge
from src.llm.base import LLMProvider, LLMRefusalError, LLMUsage, Tier
from src.repositories.chunk_repo import ChunkFilters
from src.services.retrieval import prepare_query, retrieve

RETRIEVAL_MODE = "semantic"  # best measured mode (ADR 0002)
DEFAULT_SOURCES = 8


@dataclass(slots=True, frozen=True)
class VerifiedClaim:
    text: str
    chunk_ids: list[uuid.UUID]


@dataclass(slots=True)
class AnswerView:
    question: str
    answerable: bool
    claims: list[VerifiedClaim]
    sources: list[Chunk]  # the context given to the model, in S1..Sn order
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


async def generate_answer(llm: LLMProvider, question: str, sources: list) -> GeneratedAnswer:
    """One strong-tier call + deterministic verification. Raises LLMError except refusals,
    which become an abstention. `sources` are chunk-like (chunk_id, content, section_path, pages)."""
    try:
        result = await llm.generate_structured(
            tier=Tier.strong,
            system=SYSTEM_PROMPT,
            user=build_user_message(question, sources),
            schema=GroundedAnswer,
        )
    except LLMRefusalError:
        return GeneratedAnswer(False, [], None, "refused", None, LLMUsage())
    claims, dropped_citations, dropped_claims = verify(result.parsed, sources)
    if not claims:
        reason = "no_supported_claims" if result.parsed.answerable else "model_abstained"
        answerable = False
    else:
        # Partial answers keep their supported claims but stay flagged as not fully answerable.
        answerable = result.parsed.answerable
        reason = None if answerable else "model_abstained"
    return GeneratedAnswer(
        answerable, claims, result.parsed.missing_information, reason, result.model, result.usage,
        dropped_citations, dropped_claims,
    )


async def answer_question(
    session: AsyncSession,
    question: str,
    filters: ChunkFilters,
    *,
    llm: LLMProvider | None,
    embedder: EmbeddingProvider | None,
    bridge: QueryBridge | None = None,
    n_sources: int = DEFAULT_SOURCES,
) -> AnswerView:
    if llm is None:
        raise ServiceUnavailableError("Answering is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    started = time.perf_counter()
    query, matches = prepare_query(question, RETRIEVAL_MODE, bridge)
    hits = await retrieve(session, RETRIEVAL_MODE, query, filters, top_k=n_sources, embedder=embedder)
    sources = [h.chunk for h in hits]
    view = AnswerView(
        question=question, answerable=False, claims=[], sources=sources,
        expanded_query=query if matches else None,
    )
    if not sources:
        view.abstain_reason = "no_sources"
    else:
        g = await generate_answer(llm, question, sources)
        view.answerable, view.claims, view.abstain_reason = g.answerable, g.claims, g.abstain_reason
        view.missing_information, view.model, view.usage = g.missing_information, g.model, g.usage
        view.dropped_citations, view.dropped_claims = g.dropped_citations, g.dropped_claims
    view.took_ms = round((time.perf_counter() - started) * 1000, 1)
    return view
