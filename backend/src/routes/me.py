"""The signed-in user's own account: profile, preferences, consents, sessions, password, data
export, conversations and deletion (KVKK rights)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Request, status

from src.auth.dependencies import CurrentUser
from src.auth.jwt import access_session_id, hash_password_async, verify_password_async
from src.config import get_settings
from src.database.db_services import account as account_db
from src.database.db_services import booking as booking_db
from src.database.db_services import consent as consent_db
from src.database.db_services import llm_usage as usage_db
from src.database.db_services import messaging as messaging_db
from src.database.db_services import profile as profile_db
from src.database.db_services import push as push_db
from src.database.db_services import refresh_token as token_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services import user as user_db
from src.routes.admin_panel import admin_status
from src.routes.billing import plan_status
from src.routes.consent import consent_status_out, erase_threads_for, grant_for, withdraw_for
from src.routes.deps import AgentDep, DbDep, MailerDep, StorageDep, member_entitlements, rate_limit
from src.routes.trainer import profile_out, trainer_status
from src.schemas.auth import ChangePasswordIn, EraseNowIn, SessionOut, UserOut
from src.schemas.chat import QuotaOut
from src.schemas.consent import ArchiveOut, ConsentGrantIn, ConsentHistoryOut, ConsentStatusOut, ErasureOut
from src.schemas.profile import MeOut, ProfileOut, ProfileUpdateIn
from src.services.mail import account_archived_mail
from src.shared.errors import AuthError, NotFoundError, ServiceUnavailableError

router = APIRouter(prefix="/api/v1/me", tags=["me"])


def _session_of(request: Request) -> uuid.UUID | None:
    auth = request.headers.get("authorization", "")
    return access_session_id(auth[7:]) if auth.lower().startswith("bearer ") else None


async def _me_out(db, user) -> MeOut:
    profile = await profile_db.get_or_create(db, user.user_id)
    return MeOut(
        user=UserOut.model_validate(user),
        profile=ProfileOut.model_validate(profile),
        health_processing_allowed=await consent_db.has_health_consent(db, user.user_id),
        plan=await plan_status(db, user.user_id),
        trainer=await trainer_status(db, user.user_id),
        admin=await admin_status(db, user),
    )


@router.get("", response_model=MeOut)
async def me(user: CurrentUser, db: DbDep) -> MeOut:
    """Account, profile and consent state: the client routes to verify / onboarding / app from this."""
    return await _me_out(db, user)


@router.patch("/profile", response_model=MeOut)
async def update_profile(user: CurrentUser, db: DbDep, req: ProfileUpdateIn) -> MeOut:
    """Partial update (onboarding saves each step). Pain areas need the health_data consent (409)."""
    changes = req.model_dump(exclude_unset=True)
    if "display_name" in changes:
        await user_db.set_display_name(db, user, changes.pop("display_name"))
    if changes:
        await profile_db.update(db, user.user_id, changes)
    return await _me_out(db, user)


@router.post("/profile/complete", response_model=MeOut)
async def complete_onboarding(user: CurrentUser, db: DbDep) -> MeOut:
    await profile_db.complete_onboarding(db, user.user_id)
    return await _me_out(db, user)


@router.post(
    "/password", status_code=status.HTTP_204_NO_CONTENT, dependencies=[rate_limit("change-password", "5/minute")]
)
async def change_password(request: Request, user: CurrentUser, db: DbDep, req: ChangePasswordIn) -> None:
    """Needs the current password. Every other session is signed out; this one stays."""
    if not await verify_password_async(req.current_password, user.hashed_password):
        raise AuthError("The current password is wrong")
    await user_db.set_password(
        db, user.user_id, await hash_password_async(req.new_password), keep_family=_session_of(request)
    )


@router.get("/sessions", response_model=list[SessionOut])
async def my_sessions(request: Request, user: CurrentUser, db: DbDep) -> list[SessionOut]:
    current = _session_of(request)
    return [
        SessionOut(
            session_id=r.family_id, device=r.user_agent, last_active_at=r.created_at, current=r.family_id == current
        )
        for r in await token_db.active_sessions(db, user.user_id)
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def end_session(user: CurrentUser, db: DbDep, session_id: uuid.UUID) -> None:
    """Signs that login out (its refresh token stops working; its access token expires within 15 min)."""
    if not await token_db.revoke_family(db, user_id=user.user_id, family_id=session_id):
        raise NotFoundError("Unknown session")


@router.get("/quota", response_model=QuotaOut)
async def my_quota(user: CurrentUser, db: DbDep) -> QuotaOut:
    """AI coach messages used in the rolling 24 h window (the daily limit of /chat and /answer)."""
    used, resets_at = await usage_db.status(db, user.user_id)
    limit = (await member_entitlements(db, user.user_id)).ai_daily
    return QuotaOut(used=used, limit=limit, remaining=max(0, limit - used), resets_at=resets_at)


@router.get("/consents", response_model=ConsentStatusOut)
async def my_consents(user: CurrentUser, db: DbDep) -> ConsentStatusOut:
    return await consent_status_out(db, user.user_id)


@router.get("/consents/history", response_model=list[ConsentHistoryOut])
async def my_consent_history(user: CurrentUser, db: DbDep) -> list[ConsentHistoryOut]:
    return [ConsentHistoryOut.model_validate(c) for c in await consent_db.history(db, user.user_id)]


@router.post("/consents", response_model=ConsentStatusOut, status_code=status.HTTP_201_CREATED)
async def grant_my_consent(user: CurrentUser, db: DbDep, req: ConsentGrantIn) -> ConsentStatusOut:
    """The client must have shown the current text (version + sha256 from GET /consent-texts)."""
    return await grant_for(db, user.user_id, req)


@router.delete("/consents/{scope}", response_model=ErasureOut)
async def withdraw_my_consent(
    user: CurrentUser, agent: AgentDep, db: DbDep, storage: StorageDep, scope: str
) -> ErasureOut:
    """Withdrawing health_data also erases pain areas, body measurements, progress photos and the
    conversations."""
    return await withdraw_for(agent, db, user.user_id, scope, storage)


@router.delete("/threads", response_model=ErasureOut)
async def erase_my_threads(user: CurrentUser, agent: AgentDep, db: DbDep) -> ErasureOut:
    return ErasureOut(withdrawn=0, threads_deleted=await erase_threads_for(agent, db, user.user_id))


@router.post("/erase-now", status_code=status.HTTP_204_NO_CONTENT, dependencies=[rate_limit("erase-now", "5/minute")])
async def erase_my_account_now(
    user: CurrentUser, agent: AgentDep, db: DbDep, storage: StorageDep, req: EraseNowIn
) -> None:
    """Erasure without the waiting period (needs the password): lessons and classes of a trainer are
    canceled first, then conversations, files and the account go. Not undoable."""
    if not await verify_password_async(req.password, user.hashed_password):
        raise AuthError("The password is wrong")
    try:
        await account_db.release_trainer_commitments(db, user.user_id, datetime.now(UTC))
        await account_db.erase_account(agent, db, storage, user.user_id)
    except RuntimeError as exc:  # no agent while chat history exists: fail closed, nothing was erased
        raise ServiceUnavailableError("Conversations cannot be erased right now; try again later") from exc


@router.get("/export", dependencies=[rate_limit("export", "5/minute")])
async def export_my_data(user: CurrentUser, db: DbDep) -> dict[str, Any]:
    """Right of access: the account, profile, consent history, sessions, messages with trainers and the
    trainer profile as JSON. AI coach chats are not included: the raw messages are never stored (only
    masked text inside the agent's memory)."""
    profile = await profile_db.get_or_create(db, user.user_id)
    return {
        "user": UserOut.model_validate(user).model_dump(mode="json"),
        "profile": ProfileOut.model_validate(profile).model_dump(mode="json"),
        "consents": [
            ConsentHistoryOut.model_validate(c).model_dump(mode="json")
            for c in await consent_db.history(db, user.user_id)
        ],
        "sessions": [
            {"device": r.user_agent, "last_active_at": r.created_at.isoformat()}
            for r in await token_db.active_sessions(db, user.user_id)
        ],
        "messages": await messaging_db.export_for(db, user.user_id),
        "push_devices": [
            {"platform": d.platform, "added_at": d.created_at.isoformat()}
            for d in await push_db.devices_of(db, user.user_id)
        ],
        "bookings": [
            {
                "as": role,
                "starts_at": b.starts_at.isoformat(),
                "mode": b.mode,
                "status": b.status,
                "price": b.price,
                "note": b.note,
            }
            for role in ("member", "trainer")
            for b in await booking_db.list_for(db, user.user_id, role, limit=1000)
        ],
        "trainer_profile": (
            (await profile_out(db, user.user_id)).model_dump(mode="json")
            if await trainer_db.profile(db, user.user_id)
            else None
        ),
    }


@router.delete("", response_model=ArchiveOut)
async def delete_my_account(user: CurrentUser, db: DbDep, mailer: MailerDep) -> ArchiveOut:
    """Right to erasure, with a way back: the account is archived and every session ends. Signing in
    within `account_archive_days` restores it; after that the housekeeping job erases it for good
    (conversations, files, profile, consents ...). An app-store subscription is not canceled here."""
    days = get_settings().account_archive_days
    now = datetime.now(UTC)
    store = (await plan_status(db, user.user_id)).store or (await plan_status(db, user.user_id, "trainer")).store
    await user_db.archive(db, user.user_id, now)
    await account_db.release_trainer_commitments(db, user.user_id, now)
    purge_at = now + timedelta(days=days)
    await mailer.send(account_archived_mail(user.email, days, purge_at.strftime("%Y-%m-%d")))
    return ArchiveOut(purge_at=purge_at, store_subscription=store)
