"""Consent texts, grants, withdrawal and erasure (../../plan.md §8.8). Admin-only."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from src.auth.dependencies import require_admin
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import consent as consent_db
from src.routes.chat import require_agent
from src.routes.deps import AgentDep, DbDep
from src.schemas.consent import ConsentGrantIn, ConsentStatusOut, ConsentTextOut, ErasureOut
from src.services.privacy.consent_texts import ConsentTextMismatch, consent_text
from src.shared.constants import CONSENT_SCOPES
from src.shared.errors import ConflictError, NotFoundError

router = APIRouter(prefix="/api/v1", tags=["consent"], dependencies=[Depends(require_admin)])


@router.get("/consent-texts", response_model=list[ConsentTextOut])
async def consent_texts() -> list[ConsentTextOut]:
    """The texts a client must show before asking for consent (drafts pending legal review)."""
    texts = [consent_text(s) for s in CONSENT_SCOPES]
    return [ConsentTextOut(scope=t.scope, version=t.version, lang=t.lang, sha256=t.sha256, text=t.text) for t in texts]


async def _status(db, user_id: uuid.UUID) -> ConsentStatusOut:
    active = await consent_db.active_scopes(db, user_id)
    return ConsentStatusOut(
        user_id=user_id,
        scopes={s: {"text_version": c.text_version, "granted_at": c.granted_at} for s, c in active.items()},
        health_processing_allowed=set(CONSENT_SCOPES) <= set(active),
    )


@router.get("/users/{user_id}/consents", response_model=ConsentStatusOut)
async def consent_status(db: DbDep, user_id: uuid.UUID) -> ConsentStatusOut:
    return await _status(db, user_id)


@router.post("/users/{user_id}/consents", response_model=ConsentStatusOut, status_code=201)
async def grant_consent(db: DbDep, user_id: uuid.UUID, req: ConsentGrantIn) -> ConsentStatusOut:
    try:
        await consent_db.grant(db, user_id, req.scope, req.text_version, req.text_sha256)
    except ConsentTextMismatch as exc:
        raise ConflictError(f"Consent text mismatch: {exc}") from exc
    return await _status(db, user_id)


@router.delete("/users/{user_id}/consents/{scope}", response_model=ErasureOut)
async def withdraw_consent(agent: AgentDep, db: DbDep, user_id: uuid.UUID, scope: str) -> ErasureOut:
    """Withdraw one scope. Health data may then no longer be processed, so the user's
    conversations (which may hold coded conditions) are erased as well (§8.8 item 5)."""
    if scope not in CONSENT_SCOPES:
        raise NotFoundError(f"Unknown scope {scope!r}")
    n = await consent_db.withdraw(db, user_id, scope)
    return ErasureOut(withdrawn=n, threads_deleted=await _erase_threads(agent, db, user_id))


@router.delete("/users/{user_id}/threads", response_model=ErasureOut)
async def erase_user_threads(agent: AgentDep, db: DbDep, user_id: uuid.UUID) -> ErasureOut:
    return ErasureOut(withdrawn=0, threads_deleted=await _erase_threads(agent, db, user_id))


async def _erase_threads(agent, db, user_id: uuid.UUID) -> int:
    threads = await thread_db.list_for_user(db, user_id)
    if threads:
        agent = require_agent(agent)  # fail closed: no "erased" while checkpoints may still hold data
        for t in threads:
            await agent.delete_thread(t)
    await thread_db.forget(db, threads)
    return len(threads)
