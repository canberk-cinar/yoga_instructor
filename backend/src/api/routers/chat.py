"""Chat, consent and erasure endpoints (admin-only: no end-user auth or safety layer yet).

`user_id` is a pseudonymous id chosen by the calling client; there are no user accounts.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from src.agent.responders import render_answer
from src.api.deps import AgentDep, SessionDep, require_admin
from src.api.schemas.chat import (
    ChatRequest,
    ChatResponse,
    CitationOut,
    ConsentGrantIn,
    ConsentStatusOut,
    ConsentTextOut,
    ErasureOut,
)
from src.core.errors import ConflictError, NotFoundError, ServiceUnavailableError
from src.privacy import consent as consent_repo

router = APIRouter(dependencies=[Depends(require_admin)], tags=["chat"])


def _require(agent):
    if agent is None:
        raise ServiceUnavailableError("Chat is disabled: set YOGA_LLM_ENABLED=true (and a provider) and restart")
    return agent


@router.post("/chat", response_model=ChatResponse)
async def chat(agent: AgentDep, session: SessionDep, req: ChatRequest) -> ChatResponse:
    _require(agent)
    thread_id = req.thread_id or uuid.uuid4().hex
    exists, owner = await consent_repo.thread_owner(session, thread_id)
    if exists and owner != req.user_id:
        raise NotFoundError("Unknown thread")  # 404, not 403: do not reveal that the thread exists
    await consent_repo.touch_thread(session, thread_id, req.user_id)
    await session.commit()
    st = await agent.run(req.message, thread_id, str(req.user_id) if req.user_id else None)
    draft = st.get("draft") or {}
    citations = []
    if st.get("reply_kind") == "answer" and draft:
        _, citations = render_answer(draft, st["evidence"], st.get("language", "tr"))
    elif st.get("reply_kind") == "lesson_plan":
        citations = st["lesson"].get("citations", [])
    return ChatResponse(
        thread_id=thread_id,
        reply=st["reply"],
        reply_kind=st["reply_kind"],
        language=st.get("language", "tr"),
        intent=st.get("intent") or None,
        personal_health_context=st.get("personal_health_context", False),
        privacy={k: v for k, v in st.get("privacy", {}).items() if k != "red_flag_labels"},
        route_source=st.get("route_source") or None,
        citations=[CitationOut(**c) for c in citations],
        sufficiency=st.get("sufficiency", {}),
        safety=st.get("safety") or {},
        lesson={k: v for k, v in (st.get("lesson") or {}).items() if k != "citations"},
        intake=st.get("intake") or {},
        removed_claims=draft.get("removed_claims", []),
        retrieval_attempts=st.get("retrieval_attempts", 0),
        abstain_reason=draft.get("abstain_reason"),
        model=draft.get("model"),
        trace=st.get("trace", []),
        errors=st.get("errors", []),
    )


@router.delete("/chat/threads/{thread_id}", status_code=204)
async def delete_thread(agent: AgentDep, session: SessionDep, thread_id: str) -> None:
    exists, _ = await consent_repo.thread_owner(session, thread_id)
    if not exists:
        raise NotFoundError("Unknown thread")
    await _require(agent).delete_thread(thread_id)
    await consent_repo.forget_threads(session, [thread_id])
    await session.commit()


@router.get("/consent-texts", response_model=list[ConsentTextOut], tags=["consent"])
async def consent_texts() -> list[ConsentTextOut]:
    """The texts a client must show before asking for consent (drafts pending legal review)."""
    out = []
    for scope in consent_repo.SCOPES:
        t = consent_repo.consent_text(scope)
        out.append(ConsentTextOut(scope=t.scope, version=t.version, lang=t.lang, sha256=t.sha256, text=t.text))
    return out


async def _status(session, user_id: uuid.UUID) -> ConsentStatusOut:
    active = await consent_repo.active_scopes(session, user_id)
    return ConsentStatusOut(
        user_id=user_id,
        scopes={s: {"text_version": c.text_version, "granted_at": c.granted_at} for s, c in active.items()},
        health_processing_allowed=set(consent_repo.SCOPES) <= set(active),
    )


@router.get("/users/{user_id}/consents", response_model=ConsentStatusOut, tags=["consent"])
async def consent_status(session: SessionDep, user_id: uuid.UUID) -> ConsentStatusOut:
    return await _status(session, user_id)


@router.post("/users/{user_id}/consents", response_model=ConsentStatusOut, status_code=201, tags=["consent"])
async def grant_consent(session: SessionDep, user_id: uuid.UUID, req: ConsentGrantIn) -> ConsentStatusOut:
    try:
        await consent_repo.grant(session, user_id, req.scope, req.text_version, req.text_sha256)
    except consent_repo.ConsentTextMismatch as exc:
        raise ConflictError(f"Consent text mismatch: {exc}") from exc
    await session.commit()
    return await _status(session, user_id)


@router.delete("/users/{user_id}/consents/{scope}", response_model=ErasureOut, tags=["consent"])
async def withdraw_consent(agent: AgentDep, session: SessionDep, user_id: uuid.UUID, scope: str) -> ErasureOut:
    """Withdraw one scope. Health data then may no longer be processed, so the user's
    conversations (which may hold coded conditions) are erased as well (§8.8 item 5)."""
    if scope not in consent_repo.SCOPES:
        raise NotFoundError(f"Unknown scope {scope!r}")
    n = await consent_repo.withdraw(session, user_id, scope)
    deleted = await _erase_threads(agent, session, user_id)
    await session.commit()
    return ErasureOut(withdrawn=n, threads_deleted=deleted)


@router.delete("/users/{user_id}/threads", response_model=ErasureOut, tags=["consent"])
async def erase_user_threads(agent: AgentDep, session: SessionDep, user_id: uuid.UUID) -> ErasureOut:
    deleted = await _erase_threads(agent, session, user_id)
    await session.commit()
    return ErasureOut(withdrawn=0, threads_deleted=deleted)


async def _erase_threads(agent, session, user_id: uuid.UUID) -> int:
    threads = await consent_repo.threads_of(session, user_id)
    if threads and agent is None:
        # Fail closed: do not report success while checkpoints may still hold the data.
        raise ServiceUnavailableError("Chat agent is not running; threads cannot be erased now")
    for t in threads:
        await agent.delete_thread(t)
    await consent_repo.forget_threads(session, threads)
    return len(threads)
