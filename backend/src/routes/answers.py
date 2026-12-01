"""POST /answer — one-shot grounded answer, kept for retrieval/answer debugging.

NOTE: this endpoint bypasses the agent's privacy gate and safety screener (the question goes
to the LLM as typed). It is admin-only; user traffic must use /chat.
"""

from __future__ import annotations

import time

from fastapi import APIRouter

from src.agents.qa.nodes import RETRIEVAL_MODE, answer_from_sources, source_id
from src.auth.dependencies import AdminUser
from src.config import get_settings
from src.database.db_services import llm_usage as usage_db
from src.database.db_services import search as search_db
from src.routes.deps import BridgeDep, DbDep, EmbedderDep, LLMDep
from src.routes.search import to_filters
from src.schemas.answer import AnswerClaimOut, AnswerRequest, AnswerResponse, AnswerSourceOut, AnswerUsageOut
from src.services.retrieval import prepare_query
from src.shared.errors import ServiceUnavailableError

router = APIRouter(prefix="/api/v1/answer", tags=["answers"])


@router.post("", response_model=AnswerResponse)
async def answer(
    admin: AdminUser, db: DbDep, llm: LLMDep, embedder: EmbedderDep, bridge: BridgeDep, req: AnswerRequest
) -> AnswerResponse:
    if llm is None:
        raise ServiceUnavailableError("Answering is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    await usage_db.claim(db, admin.user_id, "answer", get_settings().llm_daily_request_limit)  # 429 when used up
    started = time.perf_counter()
    query, matches = prepare_query(req.question, RETRIEVAL_MODE, bridge if req.use_glossary else None)
    hits = await search_db.retrieve(
        db, RETRIEVAL_MODE, query, to_filters(req.filters), top_k=req.n_sources, embedder=embedder
    )
    v = await answer_from_sources(llm, req.question, [h.chunk for h in hits], expanded_query=query if matches else None)
    cited = set(v.cited_chunk_ids)
    return AnswerResponse(
        question=v.question,
        answerable=v.answerable,
        abstain_reason=v.abstain_reason,
        claims=[AnswerClaimOut(text=c.text, chunk_ids=c.chunk_ids) for c in v.claims],
        missing_information=v.missing_information,
        cites_safety_content=v.cites_safety_content,
        sources=[
            AnswerSourceOut(
                source_id=source_id(i),
                chunk_id=c.chunk_id,
                section_path=c.section_path,
                page_start=c.page_start,
                page_end=c.page_end,
                safety_critical=c.safety_critical,
                cited=c.chunk_id in cited,
            )
            for i, c in enumerate(v.sources)
        ],
        expanded_query=v.expanded_query,
        model=v.model,
        usage=AnswerUsageOut(**{k: getattr(v.usage, k) for k in AnswerUsageOut.model_fields}),
        dropped_citations=v.dropped_citations,
        dropped_claims=v.dropped_claims,
        took_ms=round((time.perf_counter() - started) * 1000, 1),
    )
