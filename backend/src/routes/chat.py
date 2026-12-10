"""Chat: one agent turn per request, for the signed-in user.

Per-IP rate limit + per-user daily quota (the turn may call the LLM). The thread belongs to the
user who opened it; anyone else gets 404.
"""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter

from src.auth.dependencies import CurrentUser
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import coach as coach_db
from src.database.db_services import consent as consent_db
from src.database.db_services import llm_usage as usage_db
from src.database.db_services import monitoring as monitoring_db
from src.routes.deps import AgentDep, DbDep, member_entitlements, rate_limit
from src.schemas.chat import ChatRequest, ChatResponse, CitationOut, HistoryMessageOut, ThreadOut
from src.shared.coaches import COACHES
from src.shared.errors import InvalidRequestError, ServiceUnavailableError

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


def require_agent(agent):
    if agent is None:
        raise ServiceUnavailableError("Chat is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    return agent


@router.post("", response_model=ChatResponse, dependencies=[rate_limit("chat", "20/minute")])
async def chat(user: CurrentUser, agent: AgentDep, db: DbDep, req: ChatRequest) -> ChatResponse:
    agent = require_agent(agent)
    thread_id = req.thread_id or uuid.uuid4().hex
    if req.coach is not None and req.coach not in COACHES:
        raise InvalidRequestError(f"Unknown coach. Choose one of: {', '.join(COACHES)}")
    # Another user's thread -> 404 (not 403); a thread never changes coach (409).
    coach = COACHES[await thread_db.claim(db, thread_id, user.user_id, req.coach)]
    limit = (await member_entitlements(db, user.user_id)).ai_daily  # free 10, Premium 100 a day
    await usage_db.claim(db, user.user_id, "chat", limit)  # 429 when used up
    # The agent never reads the DB for context: load it here (both consent scopes active?).
    user_context = {
        "health_consent": await consent_db.has_health_consent(db, user.user_id),
        "coach_ready": coach.domain in await coach_db.ready_domains(db),
    }
    started = time.perf_counter()
    st = await agent.run(req.message, thread_id, str(user.user_id), user_context, coach=coach)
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
        coach=coach.slug,
    )
    return ChatResponse(
        thread_id=thread_id,
        coach=coach.slug,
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


@router.get("/threads", response_model=list[ThreadOut])
async def my_threads(user: CurrentUser, db: DbDep, coach: str | None = None) -> list[ThreadOut]:
    """The signed-in user's conversations, newest first; `?coach=lina` for one coach."""
    return [
        ThreadOut(thread_id=t.thread_id, coach=t.coach, created_at=t.created_at, last_seen_at=t.last_seen_at)
        for t in await thread_db.threads_of(db, user.user_id, coach)
    ]


@router.get("/threads/{thread_id}/messages", response_model=list[HistoryMessageOut])
async def thread_messages(user: CurrentUser, agent: AgentDep, db: DbDep, thread_id: str) -> list[HistoryMessageOut]:
    """Replays a conversation from the agent's memory. Citations are not kept there: only the text."""
    if await thread_db.owner_of(db, thread_id) != user.user_id:
        raise thread_db.ThreadNotFound("Unknown thread")
    agent = require_agent(agent)
    out = []
    for m in await agent.history(thread_id):
        redacted = m.get("role") == "user" and m.get("content") == "[redacted]"
        out.append(
            HistoryMessageOut(
                role=m.get("role", ""), content="" if redacted else m.get("content", ""), redacted=redacted
            )
        )
    return out


@router.delete("/threads/{thread_id}", status_code=204)
async def delete_thread(user: CurrentUser, agent: AgentDep, db: DbDep, thread_id: str) -> None:
    if await thread_db.owner_of(db, thread_id) != user.user_id:
        raise thread_db.ThreadNotFound("Unknown thread")
    await require_agent(agent).delete_thread(thread_id)  # checkpoints first, then the ownership row
    await thread_db.forget(db, [thread_id])
