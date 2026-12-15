"""Account deletion: archive now, erase for good after `account_archive_days`."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import chat_thread as thread_db
from src.database.db_services import user as user_db
from src.database.db_services.trainer import document_prefix
from src.services.storage import PrivateStorage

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
