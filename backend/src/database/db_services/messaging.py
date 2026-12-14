"""Member ↔ trainer conversations and their messages."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Conversation, Message, TrainerProfile, User
from src.shared.errors import InvalidRequestError, NotFoundError

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Summary:
    conversation: Conversation
    role: str  # the caller's side: member | trainer
    other_id: uuid.UUID
    other_name: str
    last_body: str | None
    unread: bool


async def start(db: AsyncSession, member_id: uuid.UUID, trainer_id: uuid.UUID) -> Conversation:
    """The member's conversation with a published trainer (created once). Commits."""
    if member_id == trainer_id:
        raise InvalidRequestError("You cannot message yourself")
    trainer = await db.get(TrainerProfile, trainer_id)
    if trainer is None or not trainer.published:
        raise NotFoundError("Unknown trainer")
    await db.execute(
        insert(Conversation)
        .values(member_id=member_id, trainer_id=trainer_id)
        .on_conflict_do_nothing(constraint="uq_conversations_pair")
    )
    await db.commit()
    row = await db.scalar(
        select(Conversation).where(Conversation.member_id == member_id, Conversation.trainer_id == trainer_id)
    )
    assert row is not None
    return row


async def get_for(db: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID) -> tuple[Conversation, str]:
    """The conversation and the caller's side; 404 for anyone outside it."""
    row = await db.get(Conversation, conversation_id)
    if row is None or user_id not in (row.member_id, row.trainer_id):
        raise NotFoundError("Unknown conversation")
    return row, "member" if row.member_id == user_id else "trainer"


def _read_at(conv: Conversation, role: str) -> datetime | None:
    return conv.member_read_at if role == "member" else conv.trainer_read_at


def caught_up(conv: Conversation, role: str) -> bool:
    """Has this side read everything written so far?"""
    return conv.last_message_at is None or conv.last_message_at <= (_read_at(conv, role) or EPOCH)


async def summaries(db: AsyncSession, user_id: uuid.UUID) -> list[Summary]:
    convs = (
        await db.scalars(
            select(Conversation)
            .where(or_(Conversation.member_id == user_id, Conversation.trainer_id == user_id))
            .order_by(func.coalesce(Conversation.last_message_at, Conversation.created_at).desc())
            .limit(100)
        )
    ).all()
    if not convs:
        return []
    others = {c.trainer_id if c.member_id == user_id else c.member_id for c in convs}
    trainer_names = dict(
        (await db.execute(select(TrainerProfile.user_id, TrainerProfile.display_name).where(
            TrainerProfile.user_id.in_(others)))).all()
    )  # fmt: skip
    user_names = dict(
        (await db.execute(select(User.user_id, func.coalesce(User.display_name, "Öğrenci")).where(
            User.user_id.in_(others)))).all()
    )  # fmt: skip
    last = select(
        Message.conversation_id, Message.body,
        func.row_number().over(partition_by=Message.conversation_id, order_by=Message.created_at.desc()).label("n"),
    ).where(Message.conversation_id.in_([c.conversation_id for c in convs])).subquery()  # fmt: skip
    last_body = dict((await db.execute(select(last.c.conversation_id, last.c.body).where(last.c.n == 1))).all())
    out = []
    for c in convs:
        role = "member" if c.member_id == user_id else "trainer"
        other = c.trainer_id if role == "member" else c.member_id
        name = trainer_names.get(other) if role == "member" else user_names.get(other)
        unread = c.last_message_at is not None and c.last_message_at > (_read_at(c, role) or EPOCH)
        out.append(Summary(c, role, other, name or "", last_body.get(c.conversation_id), unread))
    return out


async def unread_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    return int(
        await db.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(
                or_(
                    and_(
                        Conversation.member_id == user_id,
                        Conversation.last_message_at > func.coalesce(Conversation.member_read_at, EPOCH),
                    ),
                    and_(
                        Conversation.trainer_id == user_id,
                        Conversation.last_message_at > func.coalesce(Conversation.trainer_read_at, EPOCH),
                    ),
                )
            )
        )
        or 0
    )


async def messages(
    db: AsyncSession, conversation_id: uuid.UUID, *, before: datetime | None, limit: int
) -> list[Message]:
    """Oldest first within the page; `before` pages back in time."""
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if before is not None:
        stmt = stmt.where(Message.created_at < before)
    rows = (await db.scalars(stmt.order_by(Message.created_at.desc()).limit(limit))).all()
    return list(reversed(rows))


async def send(db: AsyncSession, conv: Conversation, sender_id: uuid.UUID, role: str, body: str) -> Message:
    """Stores the message; the sender has read everything up to it. Commits."""
    now = datetime.now(UTC)
    msg = Message(conversation_id=conv.conversation_id, sender_id=sender_id, body=body, created_at=now)
    db.add(msg)
    conv.last_message_at = now
    if role == "member":
        conv.member_read_at = now
    else:
        conv.trainer_read_at = now
    await db.commit()
    await db.refresh(msg)
    return msg


async def mark_read(db: AsyncSession, conv: Conversation, role: str) -> None:
    now = datetime.now(UTC)
    if role == "member":
        conv.member_read_at = now
    else:
        conv.trainer_read_at = now
    await db.commit()


async def export_for(db: AsyncSession, user_id: uuid.UUID) -> list[dict]:
    """Right of access: the user's conversations with every message (both sides)."""
    out = []
    for s in await summaries(db, user_id):
        msgs = (await db.scalars(select(Message).where(Message.conversation_id == s.conversation.conversation_id)
                                 .order_by(Message.created_at))).all()  # fmt: skip
        out.append({
            "with": s.other_name, "as": s.role,
            "messages": [{"mine": m.sender_id == user_id, "body": m.body, "at": m.created_at.isoformat()} for m in msgs],
        })  # fmt: skip
    return out
