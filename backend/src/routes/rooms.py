"""Live lesson rooms (LiveKit). We only sign short-lived room tokens for participants inside the lesson
window; audio and video go between the browser and LiveKit, never through this API, and nothing is
recorded."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import booking as booking_db
from src.database.db_services import classes as classes_db
from src.database.db_services import lessons as lessons_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services import user as user_db
from src.routes.bookings import short_name
from src.routes.deps import DbDep, rate_limit
from src.schemas.group_class import RoomTokenOut
from src.services.livekit import RoomGrant, lesson_window, room_token
from src.shared.errors import ConflictError, ForbiddenError, ServiceUnavailableError

router = APIRouter(prefix="/api/v1/rooms", tags=["rooms"], dependencies=[rate_limit("room", "30/minute")])


def _sign(room: str, identity: uuid.UUID, name: str, admin: bool, closes: datetime) -> tuple[str, datetime]:
    s = get_settings()
    if not s.livekit_url or not s.livekit_api_key or s.livekit_api_secret is None:
        raise ServiceUnavailableError("Live rooms are not configured")
    now = datetime.now(UTC)
    ttl = min(timedelta(minutes=s.livekit_token_minutes), max(closes - now, timedelta(minutes=1)))
    grant = RoomGrant(room=room, identity=str(identity), name=name, room_admin=admin)
    return room_token(s.livekit_api_key, s.livekit_api_secret.get_secret_value(), grant, ttl, now), now + ttl


def _check_window(starts_at: datetime, minutes: int) -> datetime:
    opens, closes = lesson_window(starts_at, minutes)
    now = datetime.now(UTC)
    if now < opens:
        raise ConflictError("The room opens 15 minutes before the lesson")
    if now > closes:
        raise ConflictError("This lesson has ended")
    return closes


async def _name(db, user_id: uuid.UUID, trainer: bool) -> str:
    if trainer:
        prof = await trainer_db.profile(db, user_id)
        return prof.display_name if prof else "Hoca"
    u = await user_db.get_by_id(db, user_id)
    return short_name(u.display_name if u else None)


@router.post("/booking/{booking_id}/token", response_model=RoomTokenOut)
async def booking_room(user: CurrentUser, db: DbDep, booking_id: uuid.UUID) -> RoomTokenOut:
    """The member or trainer of a confirmed online lesson."""
    b, role = await booking_db.get_for(db, user.user_id, booking_id)
    if b.mode != "online" or b.status != "confirmed":
        raise ForbiddenError("Only confirmed online lessons have a room")
    closes = _check_window(b.starts_at, b.minutes)
    is_trainer = role == "trainer"
    token, expires = _sign(
        f"booking-{b.booking_id}", user.user_id, await _name(db, user.user_id, is_trainer), is_trainer, closes
    )
    other = await _name(db, b.member_id if is_trainer else b.trainer_id, not is_trainer)
    note = " · ".join(x for x in (b.note, b.shared_summary) if x) or None
    return RoomTokenOut(url=get_settings().livekit_url, token=token, room=f"booking-{b.booking_id}",
                        identity=str(user.user_id), expires_at=expires, title="Bire bir ders", other_name=other,
                        note=note)  # fmt: skip


@router.post("/class/{class_id}/token", response_model=RoomTokenOut)
async def class_room(user: CurrentUser, db: DbDep, class_id: uuid.UUID) -> RoomTokenOut:
    """The trainer and enrolled members of a scheduled online group class."""
    c = await classes_db.get(db, class_id)
    is_trainer = c.trainer_id == user.user_id
    if not is_trainer:
        e = await classes_db.enrollment(db, class_id, user.user_id)
        if e is None or e.status != "enrolled":
            raise ForbiddenError("Only enrolled members join the room")
    if c.mode != "online" or c.status != "scheduled":
        raise ForbiddenError("Only scheduled online classes have a room")
    closes = _check_window(c.starts_at, c.minutes)
    token, expires = _sign(
        f"class-{c.class_id}", user.user_id, await _name(db, user.user_id, is_trainer), is_trainer, closes
    )
    trainer_name = await _name(db, c.trainer_id, True)
    note = c.description or None
    if c.lesson_id is not None:
        plan = await lessons_db.get_visible(db, c.trainer_id, c.lesson_id)
        outline = " · ".join(
            f"{b['name']} ({b['minutes']} dk): {', '.join(m['name'] for m in b['moves'])}" for b in plan.blocks
        )
        note = f"{note} — {outline}" if note else outline
    return RoomTokenOut(url=get_settings().livekit_url, token=token, room=f"class-{c.class_id}",
                        identity=str(user.user_id), expires_at=expires, title=c.title,
                        other_name=None if is_trainer else trainer_name, note=note[:1000] if note else None)  # fmt: skip
