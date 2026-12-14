"""Plans and the user's subscription: free trial, and the app stores' notifications (RevenueCat).
Web purchases go through routes/payments.py."""

from __future__ import annotations

import hmac
import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Header, Response, status

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import billing as billing_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services import user as user_db
from src.routes.deps import DbDep
from src.schemas.billing import CancelIn, PlanStatusOut, StoreWebhookIn, TrialIn
from src.services.entitlements import entitlements
from src.shared import notification_texts as texts
from src.shared.errors import AuthError, ForbiddenError, ServiceUnavailableError
from src.shared.plans import FREE_PLAN, PLANS, STORE, STORE_PRODUCTS
from src.shared.plans import catalog as plans_catalog

router = APIRouter(prefix="/api/v1", tags=["billing"])
log = logging.getLogger(__name__)

# Events that change what the subscriber can use; the others (TEST, TRANSFER, PRODUCT_CHANGE, which
# is followed by a RENEWAL of the new product) need nothing from us.
STORE_EVENTS = {
    "INITIAL_PURCHASE", "RENEWAL", "UNCANCELLATION", "NON_RENEWING_PURCHASE", "SUBSCRIPTION_EXTENDED",
    "BILLING_ISSUE", "CANCELLATION", "EXPIRATION",
}  # fmt: skip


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
        store=bool(sub and sub.provider == STORE),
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


def _at(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


@router.post("/billing/revenuecat", include_in_schema=False)
async def store_webhook(
    db: DbDep, req: StoreWebhookIn, authorization: Annotated[str, Header(max_length=300)] = ""
) -> dict[str, bool]:
    """RevenueCat calls this for App Store / Play subscriptions; `app_user_id` is our user id. The
    shared secret is the Authorization header set in their dashboard. Events that can never apply are
    answered with 200, otherwise they would be retried for days."""
    secret = get_settings().revenuecat_webhook_secret
    if secret is None or not secret.get_secret_value():
        raise ServiceUnavailableError("Store purchases are not configured")
    if not hmac.compare_digest(authorization.encode(), secret.get_secret_value().encode()):
        raise AuthError("Invalid webhook authorization")
    e = req.event
    ignored = {"applied": False}
    if e.type not in STORE_EVENTS or e.expiration_at_ms is None or not e.original_transaction_id:
        return ignored
    product = STORE_PRODUCTS.get(e.product_id.split(":")[0])  # Play appends ":<base plan>"
    try:
        user_id = uuid.UUID(e.app_user_id)
    except ValueError:
        user_id = None
    if product is None or user_id is None or await user_db.get_by_id(db, user_id) is None:
        log.warning("Store event %s ignored: unknown product or account", e.type)
        return ignored
    plan, period = product
    applied = await billing_db.apply_store_event(
        db, user_id, plan=plan, period=period, external_id=e.original_transaction_id,
        access_until=_at(max(e.expiration_at_ms, e.grace_period_expiration_at_ms or 0)),
        canceled=e.type in ("CANCELLATION", "EXPIRATION"), event_at=_at(e.event_timestamp_ms),
    )  # fmt: skip
    return {"applied": applied}
