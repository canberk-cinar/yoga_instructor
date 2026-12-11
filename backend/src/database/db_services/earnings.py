"""Payout accounts and the trainers' earnings ledger."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Earning, PaymentOrder, PayoutAccount
from src.services.payments import split


async def account(db: AsyncSession, trainer_id: uuid.UUID) -> PayoutAccount | None:
    return await db.get(PayoutAccount, trainer_id, populate_existing=True)


async def save_account(db: AsyncSession, trainer_id: uuid.UUID, **fields) -> PayoutAccount:
    """Creates or replaces the payout account. Commits."""
    stmt = insert(PayoutAccount).values(trainer_id=trainer_id, **fields)
    stmt = stmt.on_conflict_do_update(
        index_elements=[PayoutAccount.trainer_id], set_={**fields, "updated_at": func.now()}
    )
    await db.execute(stmt)
    await db.commit()
    row = await account(db, trainer_id)
    assert row is not None
    return row


async def record(
    db: AsyncSession, order: PaymentOrder, trainer_id: uuid.UUID, lesson_at: datetime, minutes: int, commission_pct: int
) -> None:
    """The trainer's share of a paid order (once per order). Commits."""
    commission, net = split(order.amount, commission_pct)
    assert order.ref_id is not None
    await db.execute(
        insert(Earning)
        .values(trainer_id=trainer_id, order_id=order.order_id, purpose=order.purpose, ref_id=order.ref_id,
                lesson_at=lesson_at, lesson_minutes=minutes, gross=order.amount, commission_pct=commission_pct,
                commission=commission, net=net)
        .on_conflict_do_nothing(index_elements=[Earning.order_id])
    )  # fmt: skip
    await db.commit()


async def reverse_for_refund(db: AsyncSession, order: PaymentOrder) -> None:
    """After a refund: take back the same share of the trainer's net (no commit; the caller commits)."""
    e = await db.scalar(select(Earning).where(Earning.order_id == order.order_id))
    if e is None:
        return
    e.reversed = min(e.net, e.net * order.refunded_amount // e.gross)
    e.status = "reversed" if order.refunded_amount >= order.amount else "partially_reversed"


async def due_for_release(db: AsyncSession, now: datetime, limit: int = 100) -> list[tuple[Earning, PaymentOrder]]:
    """Pending shares whose lesson has ended and whose payment still stands."""
    rows = await db.execute(
        select(Earning, PaymentOrder)
        .join(PaymentOrder, PaymentOrder.order_id == Earning.order_id)
        .where(Earning.status.in_(("pending", "partially_reversed")), Earning.released_at.is_(None),
               Earning.lesson_at + func.make_interval(0, 0, 0, 0, 0, Earning.lesson_minutes) <= now,
               PaymentOrder.status.in_(("paid", "partially_refunded")))
        .limit(limit)
    )  # fmt: skip
    return [(e, o) for e, o in rows.all()]


async def mark_released(db: AsyncSession, earning: Earning) -> None:
    earning.released_at = datetime.now(UTC)
    if earning.status == "pending":
        earning.status = "released"
    await db.commit()


async def ledger(db: AsyncSession, trainer_id: uuid.UUID, limit: int = 200) -> list[Earning]:
    rows = await db.scalars(
        select(Earning).where(Earning.trainer_id == trainer_id).order_by(Earning.lesson_at.desc()).limit(limit)
    )
    return list(rows.all())
