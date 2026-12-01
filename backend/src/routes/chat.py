"""Chat: one agent turn per request (admin-only: no end-user auth yet).

`user_id` is a pseudonymous id chosen by the calling client; there are no user accounts.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from src.auth.dependencies import require_admin
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import consent as consent_db
from src.routes.deps import AgentDep, DbDep
from src.schemas.chat import ChatRequest, ChatResponse, CitationOut
from src.shared.errors import ServiceUnavailableError

router = APIRouter(prefix="/api/v1/chat", tags=["chat"], dependencies=[Depends(require_admin)])


def require_agent(agent):
    if agent is None:
        raise ServiceUnavailableError("Chat is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    return agent


@router.post("", response_model=ChatResponse)
async def chat(agent: AgentDep, db: DbDep, req: ChatRequest) -> ChatResponse:
    agent = require_agent(agent)
    thread_id = req.thread_id or uuid.uuid4().hex
    await thread_db.claim(db, thread_id, req.user_id)  # another user's thread -> 404 (not 403)
    # The agent never reads the DB for context: load it here (both consent scopes active?).
    user_context = {"health_consent": await consent_db.has_health_consent(db, req.user_id)}
    st = await agent.run(req.message, thread_id, str(req.user_id) if req.user_id else None, user_context)
    result = st["result"]
    return ChatResponse(
        thread_id=thread_id,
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
async def delete_thread(agent: AgentDep, db: DbDep, thread_id: str) -> None:
    if not await thread_db.exists(db, thread_id):
        raise thread_db.ThreadNotFound("Unknown thread")
    await require_agent(agent).delete_thread(thread_id)  # checkpoints first, then the ownership row
    await thread_db.forget(db, [thread_id])
