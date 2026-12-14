"""Member ↔ trainer messages. A member starts a conversation with a published trainer; either side
writes in it. Nobody outside a conversation learns it exists (404)."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Query, status

from src import push_dispatch
from src.auth.dependencies import CurrentUser
from src.database.db_services import messaging as messaging_db
from src.routes.deps import DbDep, PushDep, rate_limit
from src.schemas.notification import UnreadOut
from src.schemas.trainer import ConversationOut, MessageIn, MessageOut, StartConversationIn

router = APIRouter(prefix="/api/v1/conversations", tags=["messages"])


def _out(s: messaging_db.Summary) -> ConversationOut:
    return ConversationOut(
        conversation_id=s.conversation.conversation_id, role=s.role, other_id=s.other_id,
        other_name=s.other_name, last_body=s.last_body, last_message_at=s.conversation.last_message_at,
        unread=s.unread,
    )  # fmt: skip


@router.get("", response_model=list[ConversationOut])
async def my_conversations(user: CurrentUser, db: DbDep) -> list[ConversationOut]:
    return [_out(s) for s in await messaging_db.summaries(db, user.user_id)]


@router.get("/unread-count", response_model=UnreadOut)
async def unread(user: CurrentUser, db: DbDep) -> UnreadOut:
    return UnreadOut(unread=await messaging_db.unread_count(db, user.user_id))


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def start(user: CurrentUser, db: DbDep, req: StartConversationIn) -> ConversationOut:
    """Opens (or returns) the conversation with a published trainer."""
    conv = await messaging_db.start(db, user.user_id, req.trainer_id)
    return next(
        _out(s)
        for s in await messaging_db.summaries(db, user.user_id)
        if s.conversation.conversation_id == conv.conversation_id
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
async def read_messages(
    user: CurrentUser,
    db: DbDep,
    conversation_id: uuid.UUID,
    before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[MessageOut]:
    conv, _ = await messaging_db.get_for(db, user.user_id, conversation_id)
    rows = await messaging_db.messages(db, conv.conversation_id, before=before, limit=limit)
    return [
        MessageOut(message_id=m.message_id, mine=m.sender_id == user.user_id, body=m.body, created_at=m.created_at)
        for m in rows
    ]


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[rate_limit("message", "30/minute")],
)
async def send(
    user: CurrentUser,
    db: DbDep,
    push: PushDep,
    tasks: BackgroundTasks,
    conversation_id: uuid.UUID,
    req: MessageIn,
) -> MessageOut:
    conv, role = await messaging_db.get_for(db, user.user_id, conversation_id)
    # One push per unread run: ten quick messages ring the phone once.
    first_unread = messaging_db.caught_up(conv, "trainer" if role == "member" else "member")
    recipient = conv.trainer_id if role == "member" else conv.member_id
    m = await messaging_db.send(db, conv, user.user_id, role, req.body)
    if push is not None and first_unread:
        tasks.add_task(push_dispatch.new_message, push, recipient, conv.conversation_id)
    return MessageOut(message_id=m.message_id, mine=True, body=m.body, created_at=m.created_at)


@router.post("/{conversation_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(user: CurrentUser, db: DbDep, conversation_id: uuid.UUID) -> None:
    conv, role = await messaging_db.get_for(db, user.user_id, conversation_id)
    await messaging_db.mark_read(db, conv, role)
