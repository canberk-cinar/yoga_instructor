"""Lesson bookings between members and trainers (no payment until W8: the price is shown and paid to
the trainer). Request → trainer accepts or declines → either side may cancel → completed → review."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import booking as booking_db
from src.database.db_services import gyms as gyms_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services import training as training_db
from src.database.db_services import user as user_db
from src.database.models import Booking
from src.routes.deps import DbDep, PaymentsDep, rate_limit
from src.routes.payments import refund_booking
from src.schemas.booking import BookingIn, BookingOut, CancelOut, GymBrief, ReviewIn, ReviewOut
from src.services.booking import can_book_at, ended, free_cancellation, is_offered, modes_for
from src.shared import notification_texts as texts
from src.shared.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError

router = APIRouter(prefix="/api/v1/bookings", tags=["bookings"])


def short_name(display: str | None) -> str:
    """ "Ayşe Kılıç" → "Ayşe K." (reviews and trainer lists never show a full member name)."""
    parts = (display or "").split()
    if not parts:
        return "Öğrenci"
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."


async def booking_out(db, b: Booking, role: str, reviewed: bool, now: datetime) -> BookingOut:
    if role == "member":
        prof = await trainer_db.profile(db, b.trainer_id)
        other = prof.display_name if prof else ""
    else:
        u = await user_db.get_by_id(db, b.member_id)
        other = short_name(u.display_name if u else None)
    gym = None
    if b.gym_id:
        g = await gyms_db.get(db, b.gym_id)
        gym = GymBrief(gym_id=g.gym_id, name=g.name, district=g.district)
    is_ended = ended(b.starts_at, b.minutes, now)
    return BookingOut(
        booking_id=b.booking_id, role=role, other_id=b.trainer_id if role == "member" else b.member_id,
        other_name=other, mode=b.mode, gym=gym, starts_at=b.starts_at, minutes=b.minutes, price=b.price,
        status=b.status, note=b.note, shared_summary=b.shared_summary, canceled_by=b.canceled_by,
        free_cancel=free_cancellation(b.starts_at, now), ended=is_ended,
        can_review=role == "member" and b.status in ("confirmed", "completed") and is_ended and not reviewed,
        paid=b.paid,
    )  # fmt: skip


@router.post(
    "", response_model=BookingOut, status_code=status.HTTP_201_CREATED, dependencies=[rate_limit("booking", "20/hour")]
)
async def request_booking(user: CurrentUser, db: DbDep, req: BookingIn) -> BookingOut:
    """A lesson request at one of the trainer's open weekly times. The trainer confirms it."""
    now = datetime.now(UTC)
    prof = await trainer_db.profile(db, req.trainer_id)
    if prof is None or not prof.published:
        raise NotFoundError("Unknown trainer")
    if req.trainer_id == user.user_id:
        raise InvalidRequestError("You cannot book yourself")
    modes = modes_for(prof.place, prof.price_online, prof.price_in_person)
    if req.mode not in modes:
        raise InvalidRequestError("The trainer does not offer this kind of lesson")
    if req.mode == "in_person":
        if req.gym_id is None or not await booking_db.teaches_at(db, req.trainer_id, req.gym_id):
            raise InvalidRequestError("Pick one of the trainer's gyms")
    starts = req.starts_at.astimezone(UTC)
    if not can_book_at(starts, now) or not is_offered(await booking_db.weekly(db, req.trainer_id), starts):
        raise InvalidRequestError("This time is not open for booking")
    summary = None
    if req.share_program:
        try:
            program = await training_db.active_program(db, user.user_id)
            summary = f"{program.title} · {program.params.get('days_per_week', '?')} gün/hafta"[:400]
        except training_db.NoProgram:
            summary = None
    b = await booking_db.create(
        db, member_id=user.user_id, trainer_id=req.trainer_id, mode=req.mode,
        gym_id=req.gym_id if req.mode == "in_person" else None, starts_at=starts, price=modes[req.mode],
        note=(req.note or "").strip() or None, shared_summary=summary,
    )  # fmt: skip
    await notification_db.notify(
        db, req.trainer_id, dedupe_key=f"booking_req:{b.booking_id}",
        **texts.booking_requested(short_name(user.display_name), starts, req.mode),
    )  # fmt: skip
    return await booking_out(db, b, "member", False, now)


@router.get("", response_model=list[BookingOut])
async def my_bookings(user: CurrentUser, db: DbDep, role: Literal["member", "trainer"] = "member") -> list[BookingOut]:
    rows = await booking_db.list_for(db, user.user_id, role)
    reviewed = await booking_db.reviewed_ids(db, [b.booking_id for b in rows])
    now = datetime.now(UTC)
    return [await booking_out(db, b, role, b.booking_id in reviewed, now) for b in rows]


async def _decide(user, db, booking_id: uuid.UUID, accept: bool) -> BookingOut:
    b, role = await booking_db.get_for(db, user.user_id, booking_id)
    if role != "trainer":
        raise ForbiddenError("Only the trainer decides")
    if b.status != "requested":
        raise ConflictError("This request was already answered")
    b = await booking_db.set_status(db, b, "confirmed" if accept else "declined")
    prof = await trainer_db.profile(db, b.trainer_id)
    await notification_db.notify(
        db, b.member_id, dedupe_key=f"booking_dec:{b.booking_id}",
        **texts.booking_decided(prof.display_name if prof else "", b.starts_at, accept),
    )  # fmt: skip
    return await booking_out(db, b, role, False, datetime.now(UTC))


@router.post("/{booking_id}/accept", response_model=BookingOut)
async def accept(user: CurrentUser, db: DbDep, booking_id: uuid.UUID) -> BookingOut:
    return await _decide(user, db, booking_id, True)


@router.post("/{booking_id}/decline", response_model=BookingOut)
async def decline(user: CurrentUser, db: DbDep, booking_id: uuid.UUID) -> BookingOut:
    return await _decide(user, db, booking_id, False)


@router.post("/{booking_id}/cancel", response_model=CancelOut)
async def cancel(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, booking_id: uuid.UUID, request: Request
) -> CancelOut:
    """Either side cancels a request or a confirmed lesson before it starts. A paid lesson is refunded:
    fully by a trainer, or by a member until 24 hours before; half after that (late)."""
    now = datetime.now(UTC)
    b, role = await booking_db.get_for(db, user.user_id, booking_id)
    if b.status not in ("requested", "confirmed") or b.starts_at <= now:
        raise ConflictError("This lesson can no longer be canceled")
    late = role == "member" and not free_cancellation(b.starts_at, now)
    b = await booking_db.set_status(db, b, "canceled", canceled_by=role)
    if role == "member":
        by = short_name(user.display_name)
        target = b.trainer_id
    else:
        prof = await trainer_db.profile(db, b.trainer_id)
        by, target = (prof.display_name if prof else ""), b.member_id
    await notification_db.notify(
        db, target, dedupe_key=f"booking_cancel:{b.booking_id}",
        **texts.booking_canceled(by, b.starts_at, for_trainer=role == "member"),
    )  # fmt: skip
    ip = request.client.host if request.client else "127.0.0.1"
    refunded = await refund_booking(db, provider, b, "member" if role == "member" else "trainer", ip)
    return CancelOut(booking=await booking_out(db, b, role, False, now), late=late, refunded=refunded)


@router.post("/{booking_id}/review", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def review(user: CurrentUser, db: DbDep, booking_id: uuid.UUID, req: ReviewIn) -> ReviewOut:
    """Only the member of a lesson that took place, once."""
    b, role = await booking_db.get_for(db, user.user_id, booking_id)
    if role != "member":
        raise ForbiddenError("Only the student reviews a lesson")
    if b.status not in ("confirmed", "completed") or not ended(b.starts_at, b.minutes, datetime.now(UTC)):
        raise ConflictError("Lessons are reviewed after they take place")
    r = await booking_db.add_review(db, b, req.rating, (req.comment or "").strip() or None)
    await notification_db.notify(
        db, b.trainer_id, dedupe_key=f"review:{r.review_id}", **texts.review_received(req.rating)
    )
    return ReviewOut(review_id=r.review_id, rating=r.rating, comment=r.comment,
                     author=short_name(user.display_name), created_at=r.created_at)  # fmt: skip
