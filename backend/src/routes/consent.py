"""Consent (../../plan.md §8.8): texts are public (shown before registering), each user manages
their own consents under /me (routes/me.py), and admins can inspect / act for a user here.

The helpers below are shared by both routers: a withdrawal erases the user's conversations,
because they may hold coded health conditions (§8.8 item 5).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from src.auth.dependencies import AdminUser
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import consent as consent_db
from src.routes.chat import require_agent
from src.routes.deps import AgentDep, DbDep, StorageDep
from src.schemas.consent import ConsentGrantIn, ConsentStatusOut, ConsentTextOut, ErasureOut
from src.services.privacy.consent_texts import ConsentTextMismatch, consent_text
from src.shared.constants import CONSENT_SCOPES
from src.shared.errors import ConflictError, NotFoundError

router = APIRouter(prefix="/api/v1", tags=["consent"])


async def consent_status_out(db, user_id: uuid.UUID) -> ConsentStatusOut:
    active = await consent_db.active_scopes(db, user_id)
    return ConsentStatusOut(
        user_id=user_id,
        scopes={s: {"text_version": c.text_version, "granted_at": c.granted_at} for s, c in active.items()},
        health_processing_allowed=set(CONSENT_SCOPES) <= set(active),
    )


async def grant_for(db, user_id: uuid.UUID, req: ConsentGrantIn) -> ConsentStatusOut:
    try:
        await consent_db.grant(db, user_id, req.scope, req.text_version, req.text_sha256)
    except ConsentTextMismatch as exc:
        raise ConflictError(f"Consent text mismatch: {exc}") from exc
    return await consent_status_out(db, user_id)


async def erase_threads_for(agent, db, user_id: uuid.UUID) -> int:
    threads = await thread_db.list_for_user(db, user_id)
    if threads:
        agent = require_agent(agent)  # fail closed: no "erased" while checkpoints may still hold data
        for t in threads:
            await agent.delete_thread(t)  # checkpoints first, then the ownership rows
    await thread_db.forget(db, threads)
    return len(threads)


def photo_prefix(user_id: uuid.UUID) -> str:
    return f"photos/{user_id}"


async def withdraw_for(agent, db, user_id: uuid.UUID, scope: str, storage) -> ErasureOut:
    if scope not in CONSENT_SCOPES:
        raise NotFoundError(f"Unknown scope {scope!r}")
    n = await consent_db.withdraw(db, user_id, scope)
    if scope == "health_data":
        storage.delete_prefix(photo_prefix(user_id))  # the rows went with the withdrawal
    return ErasureOut(withdrawn=n, threads_deleted=await erase_threads_for(agent, db, user_id))


@router.get("/consent-texts", response_model=list[ConsentTextOut])
async def consent_texts() -> list[ConsentTextOut]:
    """Public: the texts a client must show before asking for consent (drafts pending legal review)."""
    texts = [consent_text(s) for s in CONSENT_SCOPES]
    return [ConsentTextOut(scope=t.scope, version=t.version, lang=t.lang, sha256=t.sha256, text=t.text) for t in texts]


@router.get("/users/{user_id}/consents", response_model=ConsentStatusOut)
async def consent_status(_: AdminUser, db: DbDep, user_id: uuid.UUID) -> ConsentStatusOut:
    return await consent_status_out(db, user_id)


@router.delete("/users/{user_id}/consents/{scope}", response_model=ErasureOut)
async def withdraw_consent(
    _: AdminUser, agent: AgentDep, db: DbDep, storage: StorageDep, user_id: uuid.UUID, scope: str
) -> ErasureOut:
    """Support action: withdraw for a user (e.g. a request received by e-mail)."""
    return await withdraw_for(agent, db, user_id, scope, storage)


@router.delete("/users/{user_id}/threads", response_model=ErasureOut)
async def erase_user_threads(_: AdminUser, agent: AgentDep, db: DbDep, user_id: uuid.UUID) -> ErasureOut:
    return ErasureOut(withdrawn=0, threads_deleted=await erase_threads_for(agent, db, user_id))
