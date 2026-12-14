"""Route-level dependencies: the request session and the components loaded at startup.

Routes only pass `db` through to db_services; they never call methods on it."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.agents.shared.llm_client import LLMProvider
from src.auth.dependencies import CurrentUser
from src.config import Settings, get_settings
from src.database.db import get_db
from src.database.db_services import admin as admin_db
from src.database.db_services import billing as billing_db
from src.database.db_services import rate_limit as rate_limit_db
from src.database.models import User, UserRole
from src.services.embedding.base import EmbeddingProvider
from src.services.entitlements import Entitlements, entitlements
from src.services.glossary.bridge import QueryBridge
from src.services.mail import Mailer
from src.services.payments import PaymentProvider
from src.services.push import PushSender
from src.services.rate_limit import Limit, bucket_for
from src.services.storage import PrivateStorage
from src.shared.errors import ForbiddenError

if TYPE_CHECKING:  # importing the agent pulls in LangGraph (~0.7 s): only when the LLM is on
    from src.agents.graph import ChatAgent

log = logging.getLogger(__name__)

DbDep = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_embedder(request: Request) -> EmbeddingProvider | None:
    return getattr(request.app.state, "embedder", None)


def get_bridge(request: Request) -> QueryBridge | None:
    return getattr(request.app.state, "bridge", None)


def get_llm(request: Request) -> LLMProvider | None:
    return getattr(request.app.state, "llm", None)


def get_agent(request: Request) -> ChatAgent | None:
    return getattr(request.app.state, "agent", None)


def get_mailer(request: Request) -> Mailer:
    return request.app.state.mailer


MailerDep = Annotated[Mailer, Depends(get_mailer)]


def get_storage(request: Request) -> PrivateStorage:
    return request.app.state.storage


StorageDep = Annotated[PrivateStorage, Depends(get_storage)]


def get_payments(request: Request) -> PaymentProvider:
    return request.app.state.payments


PaymentsDep = Annotated[PaymentProvider, Depends(get_payments)]
EmbedderDep = Annotated[EmbeddingProvider | None, Depends(get_embedder)]
BridgeDep = Annotated[QueryBridge | None, Depends(get_bridge)]
LLMDep = Annotated[LLMProvider | None, Depends(get_llm)]
AgentDep = Annotated["ChatAgent | None", Depends(get_agent)]


def require_perm(perm: str):
    """Route dependency: an admin whose panel role grants `perm` (super has all)."""

    async def check(user: CurrentUser, db: DbDep) -> User:
        if user.role != UserRole.admin or perm not in await admin_db.perms_of(db, user.admin_role):
            raise ForbiddenError(f"permission_required:{perm}")
        return user

    return Depends(check)


async def member_entitlements(db: AsyncSession, user_id) -> Entitlements:
    """The member plan's entitlements (free when there is no current subscription)."""
    sub = await billing_db.current(db, user_id, "member")
    plan = sub.plan if sub else None
    return entitlements(
        plan,
        free_ai_daily=get_settings().llm_daily_request_limit,
        plan_features=await admin_db.plan_features(db, plan or "free"),
        overrides=await admin_db.overrides(db, user_id),
    )


def get_push(request: Request) -> PushSender | None:
    return getattr(request.app.state, "push", None)


PushDep = Annotated[PushSender | None, Depends(get_push)]


def rate_limit(name: str, spec: str):
    """Route dependency: at most `spec` ("5/minute") requests per client address and `name`.
    Over the limit -> 429 with Retry-After. If the counter cannot be reached the request is
    let through (and logged): a database hiccup must not lock everyone out."""
    limit = Limit.parse(spec)

    async def check(request: Request) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        now = datetime.now(UTC)
        address = request.client.host if request.client else "unknown"
        bucket = bucket_for(name, address, settings.jwt_secret_key.get_secret_value())
        try:
            used = await rate_limit_db.hit(bucket, limit.window_start(now))
        except Exception:
            log.exception("Rate limit counter unavailable; request allowed", extra={"limit": name})
            return
        if used > limit.hits:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Too many requests ({spec}). Try again in {limit.retry_after(now)} seconds.",
                headers={"Retry-After": str(limit.retry_after(now))},
            )

    return Depends(check)
