"""Subscriptions: the current plan per audience, free trials, cancellation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Subscription
from src.shared.errors import ConflictError, NotFoundError
from src.shared.plans import PLANS, TRIAL_DAYS


class TrialUsed(ConflictError):
    """A trial was already started for this audience."""


async def current(db: AsyncSession, user_id: uuid.UUID, audience: str) -> Subscription | None:
    """The newest subscription that still gives access (canceled ones keep access until their end)."""
    return await db.scalar(
        select(Subscription)
        .where(
            Subscription.user_id == user_id,
            Subscription.audience == audience,
            Subscription.access_until > datetime.now(UTC),
        )
        .order_by(Subscription.created_at.desc())
        .limit(1)
    )


async def has_any(db: AsyncSession, user_id: uuid.UUID, audience: str) -> bool:
    """Any subscription ever (a used trial counts)."""
    return (
        await db.scalar(
            select(Subscription.subscription_id)
            .where(Subscription.user_id == user_id, Subscription.audience == audience)
            .limit(1)
        )
    ) is not None


async def start_trial(db: AsyncSession, user_id: uuid.UUID, plan: str, period: str) -> Subscription:
    """One trial per account and audience, ever. Commits."""
    audience = PLANS[plan]["audience"]
    if await has_any(db, user_id, audience):
        raise TrialUsed("The free trial was already used for this account.")
    row = Subscription(
        user_id=user_id,
        audience=audience,
        plan=plan,
        period=period,
        status="trialing",
        access_until=datetime.now(UTC) + timedelta(days=TRIAL_DAYS),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def cancel(db: AsyncSession, user_id: uuid.UUID, audience: str) -> Subscription:
    """Stops renewal; access continues until `access_until`. Commits."""
    row = await current(db, user_id, audience)
    if row is None:
        raise NotFoundError("No active subscription")
    if row.status != "canceled":
        row.status = "canceled"
        row.canceled_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(row)
    return row


async def trials_ending(db: AsyncSession, within: timedelta) -> list[Subscription]:
    """Trials (not canceled) whose access ends inside `within` from now."""
    now = datetime.now(UTC)
    rows = await db.scalars(
        select(Subscription).where(
            Subscription.status == "trialing",
            Subscription.access_until > now,
            Subscription.access_until <= now + within,
        )
    )
    return list(rows.all())


PERIOD_DAYS = {"month": 30, "year": 365}


async def activate_paid(db: AsyncSession, user_id: uuid.UUID, plan: str, period: str, provider: str) -> Subscription:
    """A paid period starts where the current access ends (a trial or earlier period is not lost). Commits."""
    audience = PLANS[plan]["audience"]
    now = datetime.now(UTC)
    cur = await current(db, user_id, audience)
    start = max(now, cur.access_until) if cur else now
    row = Subscription(
        user_id=user_id, audience=audience, plan=plan, period=period, status="active",
        access_until=start + timedelta(days=PERIOD_DAYS[period]), provider=provider,
    )  # fmt: skip
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def paid_ending(db: AsyncSession, within: timedelta) -> list[Subscription]:
    """Paid periods (no auto-renewal yet) whose access ends inside `within`, with no later period bought."""
    now = datetime.now(UTC)
    rows = (
        await db.scalars(
            select(Subscription).where(
                Subscription.status == "active", Subscription.access_until > now,
                Subscription.access_until <= now + within,
            )
        )
    ).all()  # fmt: skip
    out = []
    for s in rows:
        later = await db.scalar(
            select(Subscription.subscription_id).where(
                Subscription.user_id == s.user_id, Subscription.audience == s.audience,
                Subscription.access_until > s.access_until,
            )
        )  # fmt: skip
        if later is None:
            out.append(s)
    return out
