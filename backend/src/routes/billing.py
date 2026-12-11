"""Plans and the user's subscription. No payment yet: a paid plan starts as a free 7-day trial."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Response, status

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import billing as billing_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import trainer as trainer_db
from src.routes.deps import DbDep
from src.schemas.billing import CancelIn, PlanStatusOut, TrialIn
from src.services.entitlements import entitlements
from src.shared import notification_texts as texts
from src.shared.errors import ForbiddenError
from src.shared.plans import FREE_PLAN, PLANS
from src.shared.plans import catalog as plans_catalog

router = APIRouter(prefix="/api/v1", tags=["billing"])


async def plan_status(db, user_id: uuid.UUID, audience: str = "member") -> PlanStatusOut:
    sub = await billing_db.current(db, user_id, audience)
    slug = sub.plan if sub else FREE_PLAN[audience]
    ent = entitlements(slug, free_ai_daily=get_settings().llm_daily_request_limit)
    trial_used = sub is not None or await billing_db.has_any(db, user_id, audience)
    return PlanStatusOut(
        audience=audience,
        plan=slug,
        name=PLANS[slug]["name"],
        paid=bool(PLANS[slug]["paid"]),
        status=sub.status if sub else "free",
        access_until=sub.access_until if sub else None,
        features=sorted(ent.features),
        ai_daily=ent.ai_daily,
        trial_available=not trial_used,
    )


@router.get("/plans")
async def plans(response: Response) -> dict[str, Any]:
    """Prices, features and the comparison table (public)."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return plans_catalog()


@router.get("/subscription", response_model=PlanStatusOut)
async def my_subscription(user: CurrentUser, db: DbDep, audience: str = "member") -> PlanStatusOut:
    return await plan_status(db, user.user_id, "trainer" if audience == "trainer" else "member")


@router.post("/subscription/trial", response_model=PlanStatusOut, status_code=status.HTTP_201_CREATED)
async def start_trial(user: CurrentUser, db: DbDep, req: TrialIn) -> PlanStatusOut:
    """7 days of the paid plan, once per account and audience; no payment details are taken.
    The trainer Pro plan (lower commission) is open to approved trainers."""
    audience = PLANS[req.plan]["audience"]
    if audience == "trainer" and await trainer_db.profile(db, user.user_id) is None:
        raise ForbiddenError("Trainer plans are for approved trainers")
    row = await billing_db.start_trial(db, user.user_id, req.plan, req.period)
    await notification_db.notify(
        db, user.user_id, dedupe_key=f"trial_start:{row.subscription_id}",
        **texts.trial_started(PLANS[req.plan]["name"], row.access_until),
    )  # fmt: skip
    return await plan_status(db, user.user_id, audience)


@router.post("/subscription/cancel", response_model=PlanStatusOut)
async def cancel(user: CurrentUser, db: DbDep, req: CancelIn) -> PlanStatusOut:
    """Stops renewal; access stays until the end of the trial or period."""
    await billing_db.cancel(db, user.user_id, req.audience)
    return await plan_status(db, user.user_id, req.audience)
