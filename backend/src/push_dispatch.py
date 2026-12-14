"""Joins the push queue (db_services) with the sender (services): the job the app runs in the
background and the one-off push for a new private message."""

from __future__ import annotations

import logging
import uuid

from src.database.db import SessionLocal
from src.database.db_services import push as push_db
from src.services.push import Push, PushSender
from src.shared import notification_texts as texts
from src.shared.catalog import wants_push

log = logging.getLogger(__name__)


async def _deliver(sender: PushSender, messages: list[Push]) -> int:
    if not messages:
        return 0
    gone = await sender.send(messages)
    if gone:
        async with SessionLocal() as db:
            await push_db.forget(db, gone)
    return len(messages)


async def run_once(sender: PushSender) -> int:
    """Pushes the notifications written since the last run."""
    async with SessionLocal() as db:
        pending = await push_db.claim_pending(db)
    return await _deliver(sender, [Push(p.token, p.title, p.body, p.link) for p in pending])


async def new_message(sender: PushSender, recipient: uuid.UUID, conversation_id: uuid.UUID) -> None:
    """Tells the other side of a conversation. Never the text or the sender's name. Failures are logged:
    the message itself is already stored."""
    try:
        async with SessionLocal() as db:
            if not wants_push((await push_db.switches(db, [recipient])).get(recipient, {}), "message"):
                return
            tokens = (await push_db.reachable(db, [recipient])).get(recipient, [])
        note = texts.message_push(conversation_id)
        await _deliver(sender, [Push(t, note["title"], note["body"], note["link"]) for t in tokens])
    except Exception:
        log.exception("Message push failed")
