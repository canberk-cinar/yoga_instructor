"""Published trainer portfolios, for signed-in members."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import anyio
from fastapi import APIRouter, Query, Response

from src.auth.dependencies import CurrentUser
from src.database.db_services import booking as booking_db
from src.database.db_services import gyms as gyms_db
from src.database.db_services import shorts as shorts_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services import user as user_db
from src.routes.bookings import short_name
from src.routes.deps import DbDep, StorageDep
from src.routes.shorts import media_url
from src.routes.trainer import profile_out
from src.schemas.booking import GymBrief, ReviewOut, ReviewsOut, SlotOut, SlotsOut
from src.schemas.shorts import PortfolioClipOut
from src.schemas.trainer import TrainerProfileOut
from src.services.booking import LESSON_MINUTES, TZ, modes_for, open_slots, slot_start
from src.services.trainers import unknown_branches
from src.shared.errors import InvalidRequestError, NotFoundError

router = APIRouter(prefix="/api/v1/trainers", tags=["trainer"])


@router.get("", response_model=list[TrainerProfileOut])
async def list_trainers(
    _: CurrentUser,
    db: DbDep,
    branch: str | None = Query(default=None, max_length=60),
    city: str | None = Query(default=None, max_length=60),
    limit: int = Query(default=24, ge=1, le=60),
    offset: int = Query(default=0, ge=0),
) -> list[TrainerProfileOut]:
    if branch and unknown_branches([branch]):
        raise InvalidRequestError("Unknown expertise")
    rows = await trainer_db.published(db, branch=branch, city=city, limit=limit, offset=offset)
    return [await profile_out(db, r.user_id) for r in rows]


async def _visible(db, viewer: uuid.UUID, trainer_id: uuid.UUID):
    prof = await trainer_db.profile(db, trainer_id)
    owner = await user_db.get_by_id(db, trainer_id) if prof is not None else None
    if (
        prof is None
        or owner is None
        or owner.deletion_requested_at is not None
        or (not prof.published and viewer != trainer_id)
    ):
        raise NotFoundError("Unknown trainer")
    return prof


@router.get("/{trainer_id}", response_model=TrainerProfileOut)
async def get_trainer(user: CurrentUser, db: DbDep, trainer_id: uuid.UUID) -> TrainerProfileOut:
    """A published portfolio (an unpublished one only to its owner, for the preview)."""
    await _visible(db, user.user_id, trainer_id)
    out = await profile_out(db, trainer_id)
    out.shorts = [PortfolioClipOut(clip_id=c.clip_id, title=c.title, video_url=media_url("clip", c.clip_id))
                  for c in await shorts_db.portfolio(db, trainer_id)]  # fmt: skip
    return out


@router.get("/{trainer_id}/photo", response_class=Response)
async def trainer_photo(user: CurrentUser, db: DbDep, storage: StorageDep, trainer_id: uuid.UUID) -> Response:
    prof = await _visible(db, user.user_id, trainer_id)
    if prof.photo_key is None:
        raise NotFoundError("No photo")
    try:
        data = await anyio.to_thread.run_sync(storage.get, prof.photo_key)
    except FileNotFoundError:  # a row whose file is gone (restored backup, moved storage): no photo
        raise NotFoundError("No photo") from None
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@router.get("/{trainer_id}/slots", response_model=SlotsOut)
async def trainer_slots(
    user: CurrentUser,
    db: DbDep,
    trainer_id: uuid.UUID,
    start: date | None = None,
    days: int = Query(default=7, ge=1, le=14),
) -> SlotsOut:
    """Open lesson times (Istanbul wall time, returned in UTC) for a week; `taken` ones are shown crossed out."""
    prof = await _visible(db, user.user_id, trainer_id)
    now = datetime.now(UTC)
    first = start or now.astimezone(TZ).date()
    window = (slot_start(first, 0), slot_start(first + timedelta(days=days), 0))
    slots = open_slots(
        await booking_db.weekly(db, trainer_id), first, days, await booking_db.taken(db, trainer_id, *window), now
    )
    gyms = [GymBrief(gym_id=g.gym_id, name=g.name, district=g.district) for g in await gyms_db.gyms_of(db, trainer_id)]
    return SlotsOut(
        modes=modes_for(prof.place, prof.price_online, prof.price_in_person), minutes=LESSON_MINUTES,
        slots=[SlotOut(starts_at=s.starts_at, taken=s.taken) for s in slots], gyms=gyms,
    )  # fmt: skip


@router.get("/{trainer_id}/reviews", response_model=ReviewsOut)
async def trainer_reviews(user: CurrentUser, db: DbDep, trainer_id: uuid.UUID) -> ReviewsOut:
    await _visible(db, user.user_id, trainer_id)
    avg, count, lessons = await booking_db.rating_summary(db, trainer_id)
    items = []
    for r in await booking_db.reviews_of(db, trainer_id):
        author = await user_db.get_by_id(db, r.member_id)
        items.append(ReviewOut(review_id=r.review_id, rating=r.rating, comment=r.comment,
                               author=short_name(author.display_name if author else None), created_at=r.created_at))  # fmt: skip
    return ReviewsOut(average=avg, count=count, lessons=lessons, items=items)
