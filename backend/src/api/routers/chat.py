"""Chat endpoint: one turn through the agent graph (admin-only: no safety layer yet)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from src.agent.responders import render_answer
from src.api.deps import AgentDep, require_admin
from src.api.schemas.chat import ChatRequest, ChatResponse, CitationOut
from src.core.errors import ServiceUnavailableError

router = APIRouter(dependencies=[Depends(require_admin)], tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(agent: AgentDep, req: ChatRequest) -> ChatResponse:
    if agent is None:
        raise ServiceUnavailableError("Chat is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    thread_id = req.thread_id or uuid.uuid4().hex
    st = await agent.run(req.message, thread_id)
    draft = st.get("draft") or {}
    citations = []
    if st.get("reply_kind") == "answer" and draft:
        _, citations = render_answer(draft, st["evidence"], st.get("language", "tr"))
    return ChatResponse(
        thread_id=thread_id,
        reply=st["reply"],
        reply_kind=st["reply_kind"],
        language=st.get("language", "tr"),
        intent=st.get("intent") or None,
        personal_health_context=st.get("personal_health_context", False),
        route_source=st.get("route_source") or None,
        citations=[CitationOut(**c) for c in citations],
        sufficiency=st.get("sufficiency", {}),
        retrieval_attempts=st.get("retrieval_attempts", 0),
        abstain_reason=draft.get("abstain_reason"),
        model=draft.get("model"),
        trace=st.get("trace", []),
        errors=st.get("errors", []),
    )
