"""The bell: the signed-in user's notifications."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import notifications as notification_db
from src.routes.deps import DbDep
from src.schemas.notification import NotificationOut, UnreadOut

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
