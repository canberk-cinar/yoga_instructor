"""The signed-in user's own account: profile, consents, conversations, deletion (KVKK rights)."""

from __future__ import annotations

from fastapi import APIRouter, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import user as user_db
from src.routes.consent import consent_status_out, erase_threads_for, grant_for, withdraw_for
from src.routes.deps import AgentDep, DbDep
from src.schemas.auth import UserOut
from src.schemas.consent import ConsentGrantIn, ConsentStatusOut, ErasureOut

router = APIRouter(prefix="/api/v1/me", tags=["me"])


@router.get("", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/consents", response_model=ConsentStatusOut)
async def my_consents(user: CurrentUser, db: DbDep) -> ConsentStatusOut:
    return await consent_status_out(db, user.user_id)


@router.post("/consents", response_model=ConsentStatusOut, status_code=status.HTTP_201_CREATED)
async def grant_my_consent(user: CurrentUser, db: DbDep, req: ConsentGrantIn) -> ConsentStatusOut:
    """The client must have shown the current text (version + sha256 from GET /consent-texts)."""
    return await grant_for(db, user.user_id, req)


@router.delete("/consents/{scope}", response_model=ErasureOut)
async def withdraw_my_consent(user: CurrentUser, agent: AgentDep, db: DbDep, scope: str) -> ErasureOut:
    return await withdraw_for(agent, db, user.user_id, scope)


@router.delete("/threads", response_model=ErasureOut)
async def erase_my_threads(user: CurrentUser, agent: AgentDep, db: DbDep) -> ErasureOut:
    return ErasureOut(withdrawn=0, threads_deleted=await erase_threads_for(agent, db, user.user_id))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(user: CurrentUser, agent: AgentDep, db: DbDep) -> None:
    """Right to erasure: conversations (checkpoints) first, then the account; consents, refresh
    tokens and request logs are deleted with it (ON DELETE CASCADE)."""
    await erase_threads_for(agent, db, user.user_id)
    await user_db.delete_user(db, user.user_id)
