"""Payment orders and the refund queue. Applying a result is idempotent: an order leaves `pending`
once, whatever the number of callbacks, retries or concurrent requests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db_services import earnings as earnings_db
from src.database.models import PaymentOrder, PaymentRefund
from src.services.payments import PaymentProvider, PaymentResult
from src.shared.errors import NotFoundError

MAX_REFUND_ATTEMPTS = 5


async def create_order(db: AsyncSession, user_id: uuid.UUID, **fields) -> PaymentOrder:
    row = PaymentOrder(user_id=user_id, **fields)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def by_token(db: AsyncSession, token: str) -> PaymentOrder:
    row = await db.scalar(select(PaymentOrder).where(PaymentOrder.provider_token == token))
    if row is None:
        raise NotFoundError("Unknown payment")
    return row


async def get_for(db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> PaymentOrder:
    row = await db.get(PaymentOrder, order_id, populate_existing=True)
    if row is None or row.user_id != user_id:
        raise NotFoundError("Unknown payment")
    return row


async def list_for(db: AsyncSession, user_id: uuid.UUID, limit: int = 50) -> list[PaymentOrder]:
    rows = await db.scalars(
        select(PaymentOrder)
        .where(PaymentOrder.user_id == user_id)
        .order_by(PaymentOrder.created_at.desc())
        .limit(limit)
    )
    return list(rows.all())


async def settle(db: AsyncSession, order: PaymentOrder, result: PaymentResult) -> bool:
    """pending → paid / failed, exactly once (a conditional UPDATE). True when this call settled it as
    paid, so the caller grants what was bought. Commits."""
    if result.status == "pending":
        return False
    now = datetime.now(UTC)
    values: dict = {"status": result.status}
    if result.status == "paid":
        values |= {"paid_at": now, "provider_payment_id": result.payment_id, "provider_item_id": result.item_id}
    else:
        values |= {"failure": (result.failure or "")[:200]}
    done = await db.execute(
        update(PaymentOrder)
        .where(PaymentOrder.order_id == order.order_id, PaymentOrder.status == "pending")
        .values(**values)
        .returning(PaymentOrder.order_id)
    )
    changed = done.scalar_one_or_none() is not None
    await db.commit()
    await db.refresh(order)
    return changed and result.status == "paid"


async def paid_order(db: AsyncSession, purpose: str, ref_id: uuid.UUID, user_id: uuid.UUID) -> PaymentOrder | None:
    """The paid order for a booking / class seat (latest), if any."""
    return await db.scalar(
        select(PaymentOrder)
        .where(PaymentOrder.purpose == purpose, PaymentOrder.ref_id == ref_id, PaymentOrder.user_id == user_id,
               PaymentOrder.status.in_(("paid", "partially_refunded")))
        .order_by(PaymentOrder.paid_at.desc())
        .limit(1)
    )  # fmt: skip


async def queue_refund(db: AsyncSession, order: PaymentOrder, amount: int, reason: str) -> PaymentRefund | None:
    """Queues a refund (capped at what is left on the order). Commits."""
    queued = await db.scalar(
        select(func.coalesce(func.sum(PaymentRefund.amount), 0)).where(
            PaymentRefund.order_id == order.order_id, PaymentRefund.status != "failed"
        )
    )
    amount = min(amount, order.amount - int(queued or 0))
    if amount <= 0:
        return None
    row = PaymentRefund(order_id=order.order_id, amount=amount, reason=reason[:80])
    db.add(row)
    await db.commit()
    return row


async def process_refunds(db: AsyncSession, provider: PaymentProvider, ip: str = "127.0.0.1", limit: int = 50) -> int:
    """Sends queued refunds to the provider; failures stay queued (retried later) up to MAX_ATTEMPTS.
    Returns refunds completed. Commits per refund."""
    rows = (
        await db.scalars(
            select(PaymentRefund).where(PaymentRefund.status == "pending").order_by(PaymentRefund.created_at).limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()  # fmt: skip
    done = 0
    for r in rows:
        order = await db.get(PaymentOrder, r.order_id)
        assert order is not None
        result = await provider.refund(order.provider_item_id or "", r.amount, ip)
        r.attempts += 1
        if result.ok:
            r.status, r.provider_ref = "done", result.ref
            order.refunded_amount = min(order.amount, order.refunded_amount + r.amount)
            order.status = "refunded" if order.refunded_amount >= order.amount else "partially_refunded"
            await earnings_db.reverse_for_refund(db, order)
            done += 1
        else:
            r.last_error = (result.failure or "")[:200]
            if r.attempts >= MAX_REFUND_ATTEMPTS:
                r.status = "failed"
        await db.commit()
    return done


async def refunds_of(db: AsyncSession, order_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PaymentRefund]]:
    if not order_ids:
        return {}
    out: dict[uuid.UUID, list[PaymentRefund]] = {}
    for r in (await db.scalars(select(PaymentRefund).where(PaymentRefund.order_id.in_(order_ids)))).all():
        out.setdefault(r.order_id, []).append(r)
    return out
