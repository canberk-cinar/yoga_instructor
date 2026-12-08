"""Chat: one agent turn per request, for the signed-in user.

Per-IP rate limit + per-user daily quota (the turn may call the LLM). The thread belongs to the
user who opened it; anyone else gets 404.
"""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Request

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import consent as consent_db
from src.database.db_services import llm_usage as usage_db
from src.database.db_services import monitoring as monitoring_db
from src.routes.deps import AgentDep, DbDep
from src.schemas.chat import ChatRequest, ChatResponse, CitationOut
from src.services.rate_limit import limiter
from src.shared.errors import ServiceUnavailableError

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


def require_agent(agent):
    if agent is None:
        raise ServiceUnavailableError("Chat is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    return agent


@router.post("", response_model=ChatResponse)
@limiter.limit("20/minute")
async def chat(request: Request, user: CurrentUser, agent: AgentDep, db: DbDep, req: ChatRequest) -> ChatResponse:
    agent = require_agent(agent)
    thread_id = req.thread_id or uuid.uuid4().hex
    await thread_db.claim(db, thread_id, user.user_id)  # another user's thread -> 404 (not 403)
    await usage_db.claim(db, user.user_id, "chat", get_settings().llm_daily_request_limit)  # 429 when used up
    # The agent never reads the DB for context: load it here (both consent scopes active?).
    user_context = {"health_consent": await consent_db.has_health_consent(db, user.user_id)}
    started = time.perf_counter()
    st = await agent.run(req.message, thread_id, str(user.user_id), user_context)
    result = st["result"]
    guard = st.get("guard") or {}
    turn_id = await monitoring_db.record_turn(  # outcome only: no user, thread or text
        db,
        reply_kind=result["reply_kind"],
        language=result["language"],
        intent=st.get("intent") or None,
        guard_status=guard.get("status", "ok"),
        guard_source=guard.get("source", "rules"),
        route_source=st.get("route_source") or None,
        retrieval_attempts=st.get("retrieval_attempts", 0),
        abstain_reason=result["abstain_reason"],
        removed_claims=len(result["removed_claims"]),
        error_nodes=[e["node"] for e in st.get("errors", [])],
        duration_ms=round((time.perf_counter() - started) * 1000),
        model=result["model"],
    )
    return ChatResponse(
        thread_id=thread_id,
        turn_id=turn_id,
        reply=result["reply"],
        reply_kind=result["reply_kind"],
        language=result["language"],
        intent=st.get("intent") or None,
        personal_health_context=st.get("personal_health_context", False),
        privacy={k: v for k, v in st.get("privacy", {}).items() if k != "red_flag_labels"},
        route_source=st.get("route_source") or None,
        citations=[CitationOut(**c) for c in result["citations"]],
        sufficiency=st.get("sufficiency", {}),
        safety=st.get("safety") or {},
        lesson={k: v for k, v in (st.get("lesson") or {}).items() if k != "citations"},
        intake=st.get("intake") or {},
        removed_claims=result["removed_claims"],
        retrieval_attempts=st.get("retrieval_attempts", 0),
        abstain_reason=result["abstain_reason"],
        model=result["model"],
        trace=st.get("trace", []),
        errors=st.get("errors", []),
    )


@router.delete("/threads/{thread_id}", status_code=204)
async def delete_thread(user: CurrentUser, agent: AgentDep, db: DbDep, thread_id: str) -> None:
    if await thread_db.owner_of(db, thread_id) != user.user_id:
        raise thread_db.ThreadNotFound("Unknown thread")
    await require_agent(agent).delete_thread(thread_id)  # checkpoints first, then the ownership row
    await thread_db.forget(db, [thread_id])
