"""Payments (W8a): start a hosted checkout, take the provider's answer, grant what was bought, refund.

Never trusted from the browser: the amount (computed here) and the outcome (always read back from the
provider by token). Applying an outcome is idempotent (db_services/payments.settle)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import RedirectResponse

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import billing as billing_db
from src.database.db_services import booking as booking_db
from src.database.db_services import classes as classes_db
from src.database.db_services import earnings as earnings_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import payments as payments_db
from src.database.models import PaymentOrder, User
from src.routes.deps import DbDep, PaymentsDep, rate_limit
from src.routes.payouts import commission_pct
from src.schemas.payment import CheckoutOut, FakeCompleteIn, OrderOut, PremiumCheckoutIn, RefundOut
from src.services.payments import Buyer, CheckoutRequest, PaymentError, PaymentProvider, kurus, refund_amount, split
from src.shared.errors import ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from src.shared.plans import PLANS

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])

PAY_DEADLINE = timedelta(hours=2)  # lessons and class seats are paid at least this long before the start


def _ip(request: Request) -> str:
    return request.client.host if request.client else "127.0.0.1"


def _buyer(user: User, ip: str) -> Buyer:
    parts = (user.display_name or "Forma Üyesi").split()
    name, surname = (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (parts[0], "-")
    return Buyer(user_id=str(user.user_id), name=name[:50], surname=surname[:50], email=user.email, ip=ip)


def _return_to(order: PaymentOrder) -> str:
    return {"premium": "/premium", "booking": "/bookings", "class": "/live"}[order.purpose]


async def _start(db, provider: PaymentProvider, user: User, ip: str, *, purpose: str, ref_id: uuid.UUID | None,
                 amount: int, description: str, meta: dict | None = None,
                 split_to: tuple[str, int] | None = None) -> CheckoutOut:  # fmt: skip
    order_id = uuid.uuid4()
    req = CheckoutRequest(order_id=str(order_id), amount=amount, description=description, item_id=f"{purpose}-{ref_id or 'plan'}",
                          buyer=_buyer(user, ip), callback_url=f"{get_settings().api_public_url}/api/v1/payments/callback",
                          category="Abonelik" if purpose == "premium" else "Ders",
                          submerchant_key=split_to[0] if split_to else None,
                          submerchant_price=split_to[1] if split_to else None)  # fmt: skip
    try:
        checkout = await provider.create_checkout(req)
    except PaymentError as exc:
        raise ServiceUnavailableError(str(exc)) from exc
    await payments_db.create_order(
        db, user.user_id, order_id=order_id, purpose=purpose, ref_id=ref_id, description=description[:120], amount=amount,
        provider=provider.name, provider_token=checkout.token, meta=meta or {},
    )  # fmt: skip
    return CheckoutOut(order_id=order_id, page_url=checkout.page_url, amount=amount)


async def _split_for(db, trainer_id: uuid.UUID, amount: int) -> tuple[tuple[str, int], int]:
    """The trainer's sub-merchant and net share; members cannot pay a trainer without a payout account."""
    acc = await earnings_db.account(db, trainer_id)
    if acc is None:
        raise ConflictError("trainer_payouts_missing")
    pct = await commission_pct(db, trainer_id)
    return (acc.provider_key, split(amount, pct)[1]), pct


async def refund_now(db, provider: PaymentProvider, order: PaymentOrder, amount: int, reason: str, ip: str) -> int:
    """Queues a refund and sends it right away; a provider failure stays queued for the lifecycle job."""
    row = await payments_db.queue_refund(db, order, amount, reason)
    if row is None:
        return 0
    await payments_db.process_refunds(db, provider, ip)
    return row.amount


async def _grant(db, provider: PaymentProvider, order: PaymentOrder, ip: str) -> None:
    """What a paid order buys. If it can no longer be granted (lesson canceled meanwhile), refund it."""
    if order.purpose == "premium":
        await billing_db.activate_paid(db, order.user_id, order.meta["plan"], order.meta["period"], order.provider)
        await notification_db.notify(db, order.user_id, type="pay", title="Premium aboneliğin başladı",
                                     body="Ödemen alındı. Tüm Premium özellikler açık.", link="/premium",
                                     dedupe_key=f"paid:{order.order_id}")  # fmt: skip
        return
    assert order.ref_id is not None
    ok = (await booking_db.mark_paid(db, order.ref_id) if order.purpose == "booking"
          else await classes_db.mark_paid(db, order.ref_id, order.user_id))  # fmt: skip
    if not ok:
        await refund_now(db, provider, order, order.amount, "no longer available", ip)
        return
    if order.purpose == "booking":
        b = await booking_db.by_id(db, order.ref_id)
        at, minutes = b.starts_at, b.minutes
    else:
        c = await classes_db.get(db, order.ref_id)
        at, minutes = c.starts_at, c.minutes
    await earnings_db.record(
        db, order, uuid.UUID(order.meta["trainer_id"]), at, minutes, int(order.meta["commission_pct"])
    )


async def apply(db, provider: PaymentProvider, order: PaymentOrder, ip: str) -> PaymentOrder:
    if order.status != "pending":
        return order
    result = await provider.retrieve(order.provider_token)
    if await payments_db.settle(db, order, result):
        await _grant(db, provider, order, ip)
    return order


async def order_out(db, order: PaymentOrder) -> OrderOut:
    refunds = (await payments_db.refunds_of(db, [order.order_id])).get(order.order_id, [])
    return OrderOut(
        order_id=order.order_id, purpose=order.purpose, description=order.description, amount=order.amount,
        currency=order.currency, status=order.status, refunded_amount=order.refunded_amount, failure=order.failure,
        created_at=order.created_at, paid_at=order.paid_at, return_to=_return_to(order),
        refunds=[RefundOut(amount=r.amount, reason=r.reason, status=r.status, created_at=r.created_at) for r in refunds],
    )  # fmt: skip


# --- start a checkout ---------------------------------------------------------------------------


@router.post("/premium", response_model=CheckoutOut, dependencies=[rate_limit("checkout", "20/hour")])
async def pay_premium(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, req: PremiumCheckoutIn, request: Request
) -> CheckoutOut:
    """One paid period (month or year), added after the current access. Renewal is manual until W8b."""
    plan = PLANS["premium"]
    price = plan["price_month"] if req.period == "month" else plan["price_year"]
    label = "aylık" if req.period == "month" else "yıllık"
    return await _start(db, provider, user, _ip(request), purpose="premium", ref_id=None, amount=kurus(price),
                        description=f"Forma Premium · {label}", meta={"plan": "premium", "period": req.period})  # fmt: skip


@router.post("/booking/{booking_id}", response_model=CheckoutOut, dependencies=[rate_limit("checkout", "20/hour")])
async def pay_booking(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, booking_id: uuid.UUID, request: Request
) -> CheckoutOut:
    """A confirmed lesson is paid by its member until two hours before the start."""
    b, role = await booking_db.get_for(db, user.user_id, booking_id)
    if role != "member":
        raise ForbiddenError("Only the student pays a lesson")
    if b.status != "confirmed" or b.paid or b.price <= 0:
        raise ConflictError("This lesson cannot be paid now")
    if b.starts_at - datetime.now(UTC) < PAY_DEADLINE:
        raise ConflictError("Lessons are paid at least two hours before they start")
    split_to, pct = await _split_for(db, b.trainer_id, kurus(b.price))
    return await _start(db, provider, user, _ip(request), purpose="booking", ref_id=b.booking_id, amount=kurus(b.price),
                        description="Bire bir ders", split_to=split_to,
                        meta={"trainer_id": str(b.trainer_id), "commission_pct": pct})  # fmt: skip


@router.post("/class/{class_id}", response_model=CheckoutOut, dependencies=[rate_limit("checkout", "20/hour")])
async def pay_class(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, class_id: uuid.UUID, request: Request
) -> CheckoutOut:
    """An enrolled seat is paid until two hours before the start; unpaid seats are released then."""
    c = await classes_db.get(db, class_id)
    e = await classes_db.enrollment(db, class_id, user.user_id)
    if e is None or e.status != "enrolled":
        raise ForbiddenError("Join the class first")
    if e.paid or c.price <= 0 or c.status != "scheduled":
        raise ConflictError("This seat cannot be paid now")
    if c.starts_at - datetime.now(UTC) < PAY_DEADLINE:
        raise ConflictError("Seats are paid at least two hours before the class")
    split_to, pct = await _split_for(db, c.trainer_id, kurus(c.price))
    return await _start(db, provider, user, _ip(request), purpose="class", ref_id=c.class_id, amount=kurus(c.price),
                        description=f"Grup dersi · {c.title}"[:120], split_to=split_to,
                        meta={"trainer_id": str(c.trainer_id), "commission_pct": pct})  # fmt: skip


# --- the provider's answer ----------------------------------------------------------------------


@router.post("/callback", include_in_schema=False)
async def callback(
    db: DbDep, provider: PaymentsDep, token: Annotated[str, Form(max_length=120)], request: Request
) -> RedirectResponse:
    """The hosted page posts the browser back here with a token. The outcome is read from the provider
    (never from this form), then the browser goes to the result screen."""
    try:
        order = await payments_db.by_token(db, token)
        await apply(db, provider, order, _ip(request))
        target = f"/pay/result/{order.order_id}"
    except NotFoundError:
        target = "/pay/result/unknown"
    return RedirectResponse(get_settings().app_base_url.rstrip("/") + target, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/fake/{token}/complete", response_model=OrderOut)
async def fake_complete(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, token: str, req: FakeCompleteIn, request: Request
) -> OrderOut:
    """Development/test only: the simulated card page reports its outcome."""
    from src.services.payments.fake import FakeProvider

    if not isinstance(provider, FakeProvider) or get_settings().env == "prod":
        raise NotFoundError("Not found")
    order = await payments_db.by_token(db, token)
    if order.user_id != user.user_id:
        raise NotFoundError("Unknown payment")
    try:
        provider.complete(token, req.success)
    except KeyError:
        raise NotFoundError("Unknown payment") from None
    return await order_out(db, await apply(db, provider, order, _ip(request)))


# --- history ------------------------------------------------------------------------------------


@router.get("/orders", response_model=list[OrderOut])
async def my_orders(user: CurrentUser, db: DbDep) -> list[OrderOut]:
    return [await order_out(db, o) for o in await payments_db.list_for(db, user.user_id)]


@router.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, order_id: uuid.UUID, request: Request
) -> OrderOut:
    """A pending order is checked with the provider again (e.g. the browser never came back)."""
    order = await payments_db.get_for(db, user.user_id, order_id)
    return await order_out(db, await apply(db, provider, order, _ip(request)))


# --- refunds on cancellation (used by bookings and classes) --------------------------------------


async def refund_booking(
    db, provider: PaymentProvider, booking, by: Literal["member", "trainer", "system"], ip: str
) -> int:
    if not booking.paid:
        return 0
    order = await payments_db.paid_order(db, "booking", booking.booking_id, booking.member_id)
    if order is None:
        return 0
    amount = refund_amount(order.amount, booking.starts_at, datetime.now(UTC), by)
    return await refund_now(db, provider, order, amount, f"booking canceled by {by}", ip)


async def refund_seat(
    db, provider: PaymentProvider, cls, member_id: uuid.UUID, by: Literal["member", "trainer", "system"], ip: str
) -> int:
    order = await payments_db.paid_order(db, "class", cls.class_id, member_id)
    if order is None:
        return 0
    amount = refund_amount(order.amount, cls.starts_at, datetime.now(UTC), by)
    return await refund_now(db, provider, order, amount, f"class seat canceled by {by}", ip)
