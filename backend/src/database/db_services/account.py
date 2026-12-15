"""Account deletion: archive now, erase for good after `account_archive_days`."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import booking as booking_db
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import classes as classes_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import payments as payments_db
from src.database.db_services import user as user_db
from src.database.db_services.trainer import document_prefix
from src.database.models import Booking, GroupClass
from src.services.storage import PrivateStorage
from src.shared import notification_texts as texts

log = logging.getLogger(__name__)


def photo_prefix(user_id: uuid.UUID) -> str:
    return f"photos/{user_id}"


async def erase_account(agent, db, storage: PrivateStorage, user_id: uuid.UUID) -> None:
    """Conversations (checkpoints) first, then the account: profile, consents, codes, tokens and logs go
    with it (ON DELETE CASCADE); then the files. Fails closed: with chat history but no agent the
    account stays."""
    threads = await thread_db.list_for_user(db, user_id)
    if threads:
        if agent is None:
            raise RuntimeError("Chat agent unavailable: cannot erase checkpoints")
        for t in threads:
            await agent.delete_thread(t)
    await thread_db.forget(db, threads)
    await user_db.delete_user(db, user_id)
    storage.delete_prefix(document_prefix(user_id))
    storage.delete_prefix(photo_prefix(user_id))


async def purge_archived(agent, storage: PrivateStorage) -> int:
    """Erases accounts whose window is over. One failure does not stop the others."""
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().account_archive_days)
    done = 0
    async with SessionLocal() as db:
        ids = await user_db.due_for_erasure(db, cutoff)
    for user_id in ids:
        try:
            async with SessionLocal() as db:
                await erase_account(agent, db, storage, user_id)
            done += 1
        except Exception:
            log.exception("Account erasure failed", extra={"user_id": str(user_id)})
    return done


async def release_trainer_commitments(db, trainer_id: uuid.UUID, now: datetime) -> tuple[int, int]:
    """A trainer who deletes the account: upcoming lessons (requested or confirmed) and scheduled group
    classes are canceled, every member is notified and paid money is queued for a full refund (sent by
    the lifecycle job). Returns (lessons, classes). The past is left alone."""
    lessons = (
        await db.scalars(
            select(Booking).where(
                Booking.trainer_id == trainer_id,
                Booking.status.in_(("requested", "confirmed")),
                Booking.starts_at > now,
            )
        )
    ).all()
    for b in lessons:
        await booking_db.set_status(db, b, "canceled", canceled_by="trainer")
        await notification_db.notify(
            db, b.member_id, dedupe_key=f"booking_cancel:{b.booking_id}", **texts.booking_trainer_left(b.starts_at)
        )
        order = await payments_db.paid_order(db, "booking", b.booking_id, b.member_id) if b.paid else None
        if order is not None:
            await payments_db.queue_refund(db, order, order.amount, "trainer closed the account")

    classes = (
        await db.scalars(
            select(GroupClass).where(
                GroupClass.trainer_id == trainer_id, GroupClass.status == "scheduled", GroupClass.starts_at > now
            )
        )
    ).all()
    for c in classes:
        paid = await classes_db.paid_members(db, c.class_id) if c.price > 0 else []
        members = await classes_db.cancel(db, c, "trainer closed the account")
        for m in paid:
            order = await payments_db.paid_order(db, "class", c.class_id, m)
            if order is not None:
                await payments_db.queue_refund(db, order, order.amount, "trainer closed the account")
        for m in members:
            await notification_db.notify(
                db,
                m,
                dedupe_key=f"class_cancel:{c.class_id}",
                **texts.class_canceled(c.title, c.starts_at, minimum=False),
            )
    return len(lessons), len(classes)
