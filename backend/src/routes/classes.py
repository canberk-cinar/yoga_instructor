"""Group classes: the live catalog for members, scheduling and management for trainers.
No payment until W8: the fee is shown and paid to the trainer."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Request, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import booking as booking_db
from src.database.db_services import classes as classes_db
from src.database.db_services import gyms as gyms_db
from src.database.db_services import lessons as lessons_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import trainer as trainer_db
from src.database.models import GroupClass
from src.routes.bookings import short_name
from src.routes.deps import DbDep, PaymentsDep, rate_limit
from src.routes.payments import refund_seat
from src.schemas.booking import GymBrief
from src.schemas.group_class import (
    AttendanceIn,
    CancelClassIn,
    ClassDetailOut,
    ClassIn,
    ClassOut,
    EnrollOut,
    ParticipantOut,
)
from src.services.livekit import lesson_window
from src.services.trainers import unknown_branches
from src.shared import notification_texts as texts
from src.shared.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError

router = APIRouter(prefix="/api/v1", tags=["classes"])

MIN_LEAD = timedelta(hours=3)


def _ip(request: Request) -> str:
    return request.client.host if request.client else "127.0.0.1"


HORIZON = timedelta(days=60)


async def class_out(db, c: GroupClass, viewer: uuid.UUID, counts=None, my_status=None, now=None) -> ClassOut:
    now = now or datetime.now(UTC)
    enrolled, waitlisted = (counts or await classes_db.counts(db, [c.class_id])).get(c.class_id, (0, 0))
    prof = await trainer_db.profile(db, c.trainer_id)
    gym = None
    if c.gym_id:
        g = await gyms_db.get(db, c.gym_id)
        gym = GymBrief(gym_id=g.gym_id, name=g.name, district=g.district)
    e = await classes_db.enrollment(db, c.class_id, viewer) if viewer != c.trainer_id else None
    if my_status is None and e is not None:
        my_status = e.status if e.status in ("enrolled", "waitlisted") else None
    my_paid = bool(e and e.paid)
    opens, closes = lesson_window(c.starts_at, c.minutes)
    in_room = viewer == c.trainer_id or my_status == "enrolled"
    return ClassOut(
        class_id=c.class_id, trainer_id=c.trainer_id, trainer_name=prof.display_name if prof else "", title=c.title,
        branch=c.branch, level=c.level, description=c.description, mode=c.mode, gym=gym, starts_at=c.starts_at,
        minutes=c.minutes, capacity=c.capacity, min_participants=c.min_participants, price=c.price, status=c.status,
        cancel_reason=c.cancel_reason, enrolled=enrolled, waitlisted=waitlisted, my_status=my_status,
        room_open=c.mode == "online" and c.status == "scheduled" and in_room and opens <= now <= closes,
        my_paid=my_paid,
        lesson_id=c.lesson_id,
    )  # fmt: skip


@router.get("/classes", response_model=list[ClassOut])
async def catalog(
    user: CurrentUser,
    db: DbDep,
    branch: str | None = Query(default=None, max_length=60),
    mode: Literal["online", "in_person"] | None = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[ClassOut]:
    """Upcoming scheduled classes, soonest first."""
    now = datetime.now(UTC)
    rows = await classes_db.catalog(db, branch=branch, mode=mode, now=now, limit=limit)
    counts = await classes_db.counts(db, [c.class_id for c in rows])
    return [await class_out(db, c, user.user_id, counts, now=now) for c in rows]


@router.get("/classes/mine", response_model=list[ClassOut])
async def my_classes(user: CurrentUser, db: DbDep) -> list[ClassOut]:
    rows = await classes_db.mine(db, user.user_id)
    counts = await classes_db.counts(db, [c.class_id for c, _ in rows])
    return [await class_out(db, c, user.user_id, counts, my_status=e.status) for c, e in rows]


@router.get("/classes/{class_id}", response_model=ClassDetailOut)
async def get_class(user: CurrentUser, db: DbDep, class_id: uuid.UUID) -> ClassDetailOut:
    c = await classes_db.get(db, class_id)
    base = await class_out(db, c, user.user_id)
    out = ClassDetailOut(**base.model_dump())
    if user.user_id == c.trainer_id:
        out.participants = [
            ParticipantOut(member_id=e.member_id, name=short_name(n), status=e.status, attended=e.attended)
            for e, n in await classes_db.participants(db, class_id)
        ]
    return out


@router.post("/classes/{class_id}/enroll", response_model=EnrollOut, dependencies=[rate_limit("enroll", "30/hour")])
async def enroll(user: CurrentUser, db: DbDep, class_id: uuid.UUID) -> EnrollOut:
    """A seat, or a waitlist place when the class is full."""
    c = await classes_db.get(db, class_id)
    if c.trainer_id == user.user_id:
        raise InvalidRequestError("You teach this class")
    state = await classes_db.enroll(db, class_id, user.user_id, datetime.now(UTC))
    c = await classes_db.get(db, class_id)
    await notification_db.notify(
        db, user.user_id, dedupe_key=f"class_join:{class_id}:{state}",
        **texts.class_joined(c.title, c.starts_at, waitlisted=state == "waitlisted"),
    )  # fmt: skip
    return EnrollOut(status=state, class_=await class_out(db, c, user.user_id, my_status=state))


@router.post("/classes/{class_id}/leave", response_model=ClassOut)
async def leave(user: CurrentUser, db: DbDep, provider: PaymentsDep, class_id: uuid.UUID, request: Request) -> ClassOut:
    """Frees the seat; the first on the waitlist takes it and is notified. A paid seat is refunded
    in full until 24 hours before, half after that."""
    c = await classes_db.get(db, class_id)
    if c.status != "scheduled" or c.starts_at <= datetime.now(UTC):
        raise ConflictError("This class can no longer be left")
    paid = await classes_db.was_paid(db, class_id, user.user_id)
    promoted = await classes_db.leave(db, class_id, user.user_id)
    if paid and c.price > 0:
        await refund_seat(db, provider, c, user.user_id, "member", _ip(request))
    if promoted is not None:
        await notification_db.notify(db, promoted, dedupe_key=f"class_promoted:{class_id}",
                                     **texts.class_promoted(c.title, c.starts_at))  # fmt: skip
    return await class_out(db, c, user.user_id)


# --- trainer side -----------------------------------------------------------------------------


async def _own_class(db, user_id: uuid.UUID, class_id: uuid.UUID) -> GroupClass:
    c = await classes_db.get(db, class_id)
    if c.trainer_id != user_id:
        raise NotFoundError("Unknown class")
    return c


@router.post("/trainer/classes", response_model=ClassOut, status_code=status.HTTP_201_CREATED)
async def create_class(user: CurrentUser, db: DbDep, req: ClassIn) -> ClassOut:
    prof = await trainer_db.profile(db, user.user_id)
    if prof is None:
        raise ForbiddenError("Only trainers schedule classes")
    if unknown_branches([req.branch]):
        raise InvalidRequestError("Unknown expertise")
    now = datetime.now(UTC)
    starts = req.starts_at.astimezone(UTC)
    if not (now + MIN_LEAD <= starts <= now + HORIZON):
        raise InvalidRequestError("Classes start at least 3 hours and at most 60 days ahead")
    if req.lesson_id is not None:
        await lessons_db.get_visible(db, user.user_id, req.lesson_id)
    if req.mode == "in_person" and not await booking_db.teaches_at(db, user.user_id, req.gym_id):  # type: ignore[arg-type]
        raise InvalidRequestError("Pick one of your gyms")
    c = await classes_db.create(
        db, user.user_id, title=req.title.strip(), branch=req.branch, level=req.level,
        description=req.description.strip(), mode=req.mode, gym_id=req.gym_id if req.mode == "in_person" else None,
        starts_at=starts, minutes=req.minutes, capacity=req.capacity, min_participants=req.min_participants,
        price=req.price, lesson_id=req.lesson_id,
    )  # fmt: skip
    return await class_out(db, c, user.user_id)


@router.get("/trainer/classes", response_model=list[ClassOut])
async def trainer_classes(user: CurrentUser, db: DbDep) -> list[ClassOut]:
    rows = await classes_db.of_trainer(db, user.user_id)
    counts = await classes_db.counts(db, [c.class_id for c in rows])
    return [await class_out(db, c, user.user_id, counts) for c in rows]


@router.post("/trainer/classes/{class_id}/cancel", response_model=ClassOut)
async def cancel_class(
    user: CurrentUser, db: DbDep, provider: PaymentsDep, class_id: uuid.UUID, req: CancelClassIn, request: Request
) -> ClassOut:
    """Everyone is notified; every paid seat is refunded in full."""
    c = await _own_class(db, user.user_id, class_id)
    paid = await classes_db.paid_members(db, class_id) if c.price > 0 else []
    members = await classes_db.cancel(db, c, req.reason.strip())
    for m in paid:
        await refund_seat(db, provider, c, m, "trainer", _ip(request))
    for member in members:
        await notification_db.notify(db, member, dedupe_key=f"class_cancel:{class_id}",
                                     **texts.class_canceled(c.title, c.starts_at, minimum=False))  # fmt: skip
    return await class_out(db, c, user.user_id)


@router.post(
    "/trainer/classes/{class_id}/remind", response_model=ClassOut, dependencies=[rate_limit("remind", "10/hour")]
)
async def remind(user: CurrentUser, db: DbDep, class_id: uuid.UUID) -> ClassOut:
    """One reminder per class to everyone enrolled (repeat presses are ignored)."""
    c = await _own_class(db, user.user_id, class_id)
    if c.status != "scheduled":
        raise ConflictError("This class is not scheduled")
    for e, _ in await classes_db.participants(db, class_id):
        if e.status == "enrolled":
            await notification_db.notify(db, e.member_id, dedupe_key=f"class_remind:{class_id}",
                                         **texts.class_reminder(c.title, c.starts_at))  # fmt: skip
    return await class_out(db, c, user.user_id)


@router.put("/trainer/classes/{class_id}/attendance", response_model=ClassDetailOut)
async def attendance(user: CurrentUser, db: DbDep, class_id: uuid.UUID, req: AttendanceIn) -> ClassDetailOut:
    c = await _own_class(db, user.user_id, class_id)
    if c.starts_at > datetime.now(UTC):
        raise ConflictError("Attendance is taken once the class has started")
    await classes_db.mark_attended(db, class_id, set(req.present))
    return await get_class(user, db, class_id)
