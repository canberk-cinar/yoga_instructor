"""The bell: the signed-in user's notifications."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, status

from src.auth.dependencies import CurrentUser
from src.auth.jwt import access_session_id
from src.database.db_services import notifications as notification_db
from src.database.db_services import push as push_db
from src.routes.deps import DbDep, rate_limit
from src.schemas.notification import DeviceIn, DeviceRemoveIn, NotificationOut, UnreadOut
from src.shared.errors import InvalidRequestError

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])

Kind = Literal["advice", "booking", "wait", "remind", "coach", "pay", "group", "consent", "system"]


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    user: CurrentUser,
    db: DbDep,
    unread: bool = False,
    type: Annotated[list[Kind] | None, Query()] = None,
) -> list[NotificationOut]:
    """Newest first, at most 50; `?unread=true`, `?type=booking&type=wait`."""
    rows = await notification_db.list_for(db, user.user_id, unread_only=unread, types=list(type) if type else None)
    return [NotificationOut.model_validate(r) for r in rows]


@router.get("/unread-count", response_model=UnreadOut)
async def unread(user: CurrentUser, db: DbDep) -> UnreadOut:
    return UnreadOut(unread=await notification_db.unread_count(db, user.user_id))


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(user: CurrentUser, db: DbDep, notification_id: uuid.UUID) -> None:
    await notification_db.mark_read(db, user.user_id, notification_id)


@router.post("/read-all", response_model=UnreadOut)
async def mark_all_read(user: CurrentUser, db: DbDep) -> UnreadOut:
    await notification_db.mark_all_read(db, user.user_id)
    return UnreadOut(unread=0)


@router.post("/devices", status_code=status.HTTP_204_NO_CONTENT, dependencies=[rate_limit("device", "20/hour")])
async def register_device(request: Request, user: CurrentUser, db: DbDep, req: DeviceIn) -> None:
    """The phone's push token. It lasts as long as this login does."""
    session_id = access_session_id(request.headers.get("authorization", "")[7:])
    if session_id is None:
        raise InvalidRequestError("Sign in again to turn on push notifications")
    await push_db.register(db, user.user_id, session_id, req.token, req.platform)


@router.post("/devices/remove", status_code=status.HTTP_204_NO_CONTENT)
async def remove_device(user: CurrentUser, db: DbDep, req: DeviceRemoveIn) -> None:
    await push_db.unregister(db, user.user_id, req.token)
