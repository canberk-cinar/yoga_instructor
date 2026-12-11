"""Weekly availability, bookings and reviews."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Availability, Booking, Review, TrainerGym
from src.services.booking import LESSON_MINUTES
from src.shared.errors import ConflictError, NotFoundError

LIVE = ("requested", "confirmed")


class SlotTaken(ConflictError):
    """Someone else holds this time."""


async def weekly(db: AsyncSession, trainer_id: uuid.UUID) -> set[tuple[int, int]]:
    rows = await db.execute(
        select(Availability.weekday, Availability.minute_of_day).where(Availability.trainer_id == trainer_id)
    )
    return {(int(w), int(m)) for w, m in rows.all()}


async def set_weekly(db: AsyncSession, trainer_id: uuid.UUID, slots: set[tuple[int, int]]) -> None:
    """Replaces the weekly grid. Existing bookings are kept. Commits."""
    await db.execute(delete(Availability).where(Availability.trainer_id == trainer_id))
    if slots:
        await db.execute(
            insert(Availability).values(
                [{"trainer_id": trainer_id, "weekday": w, "minute_of_day": m} for w, m in sorted(slots)]
            )
        )
    await db.commit()


async def taken(db: AsyncSession, trainer_id: uuid.UUID, start: datetime, end: datetime) -> set[datetime]:
    rows = await db.scalars(
        select(Booking.starts_at).where(
            Booking.trainer_id == trainer_id, Booking.status.in_(LIVE),
            Booking.starts_at >= start, Booking.starts_at < end,
        )
    )  # fmt: skip
    return set(rows.all())


async def teaches_at(db: AsyncSession, trainer_id: uuid.UUID, gym_id: uuid.UUID) -> bool:
    return (
        await db.scalar(
            select(TrainerGym.gym_id).where(TrainerGym.trainer_id == trainer_id, TrainerGym.gym_id == gym_id)
        )
        is not None
    )


async def create(db: AsyncSession, **fields) -> Booking:
    """A request; the partial unique index turns a race for the same slot into SlotTaken. Commits."""
    row = Booking(minutes=LESSON_MINUTES, **fields)
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise SlotTaken("This time was just taken") from exc
    await db.refresh(row)
    return row


async def list_for(db: AsyncSession, user_id: uuid.UUID, role: str, limit: int = 100) -> list[Booking]:
    col = Booking.member_id if role == "member" else Booking.trainer_id
    rows = await db.scalars(select(Booking).where(col == user_id).order_by(Booking.starts_at.desc()).limit(limit))
    return list(rows.all())


async def get_for(db: AsyncSession, user_id: uuid.UUID, booking_id: uuid.UUID) -> tuple[Booking, str]:
    row = await db.get(Booking, booking_id)
    if row is None or user_id not in (row.member_id, row.trainer_id):
        raise NotFoundError("Unknown booking")
    return row, "member" if row.member_id == user_id else "trainer"


async def set_status(db: AsyncSession, row: Booking, status: str, *, canceled_by: str | None = None) -> Booking:
    row.status = status
    if status in ("confirmed", "declined"):
        row.decided_at = datetime.now(UTC)
    if canceled_by:
        row.canceled_by = canceled_by
    await db.commit()
    await db.refresh(row)
    return row


async def complete_ended(db: AsyncSession) -> int:
    """Housekeeping: confirmed lessons whose time has passed become completed; stale requests (the
    start passed without an answer) are declined. Commits."""
    now = datetime.now(UTC)
    done = await db.execute(
        update(Booking)
        .where(Booking.status == "confirmed", Booking.starts_at + func.make_interval(0, 0, 0, 0, 0, Booking.minutes) <= now)
        .values(status="completed")
    )  # fmt: skip
    stale = await db.execute(
        update(Booking).where(Booking.status == "requested", Booking.starts_at <= now).values(status="declined", decided_at=now)
    )  # fmt: skip
    await db.commit()
    return (getattr(done, "rowcount", 0) or 0) + (getattr(stale, "rowcount", 0) or 0)


async def add_review(db: AsyncSession, booking: Booking, rating: int, comment: str | None) -> Review:
    row = Review(booking_id=booking.booking_id, member_id=booking.member_id, trainer_id=booking.trainer_id,
                 rating=rating, comment=comment)  # fmt: skip
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("This lesson was already reviewed") from exc
    await db.refresh(row)
    return row


async def reviewed_ids(db: AsyncSession, booking_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not booking_ids:
        return set()
    return set((await db.scalars(select(Review.booking_id).where(Review.booking_id.in_(booking_ids)))).all())


async def reviews_of(db: AsyncSession, trainer_id: uuid.UUID, limit: int = 20) -> list[Review]:
    rows = await db.scalars(
        select(Review).where(Review.trainer_id == trainer_id).order_by(Review.created_at.desc()).limit(limit)
    )
    return list(rows.all())


async def rating_summary(db: AsyncSession, trainer_id: uuid.UUID) -> tuple[float | None, int, int]:
    """(average rating, review count, completed lessons)."""
    avg, n = (
        await db.execute(select(func.avg(Review.rating), func.count()).where(Review.trainer_id == trainer_id))
    ).one()
    lessons = await db.scalar(
        select(func.count()).select_from(Booking).where(Booking.trainer_id == trainer_id, Booking.status == "completed")
    )
    return (round(float(avg), 1) if avg is not None else None), int(n), int(lessons or 0)


async def mark_paid(db: AsyncSession, booking_id: uuid.UUID) -> bool:
    """Marks a still-confirmed lesson paid. False when it was canceled meanwhile (refund it). Commits."""
    done = await db.execute(
        update(Booking).where(Booking.booking_id == booking_id, Booking.status == "confirmed").values(paid=True)
        .returning(Booking.booking_id)
    )  # fmt: skip
    ok = done.scalar_one_or_none() is not None
    await db.commit()
    return ok


async def cancel_unpaid(db: AsyncSession, deadline: datetime) -> list[Booking]:
    """Confirmed lessons still unpaid when the payment deadline passes are canceled (system). Commits."""
    rows = (
        await db.scalars(
            select(Booking).where(Booking.status == "confirmed", Booking.paid.is_(False), Booking.price > 0,
                                  Booking.starts_at <= deadline, Booking.starts_at > datetime.now(UTC))
        )
    ).all()  # fmt: skip
    for b in rows:
        b.status, b.canceled_by = "canceled", "system"
    await db.commit()
    return list(rows)


async def by_id(db: AsyncSession, booking_id: uuid.UUID) -> Booking:
    row = await db.get(Booking, booking_id)
    if row is None:
        raise NotFoundError("Unknown booking")
    return row
