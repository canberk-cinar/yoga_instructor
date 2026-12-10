"""Periodic cleanup of rows that are only useful for a limited time.

Each purge owns its session and commits; `run_once` isolates failures so one broken purge never
blocks the others (or the application)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import CursorResult, delete

from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import auth_code as auth_code_db
from src.database.db_services import billing as billing_db
from src.database.db_services import booking as booking_db
from src.database.db_services import classes as classes_db
from src.database.db_services import monitoring as monitoring_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import rate_limit as rate_limit_db
from src.database.db_services import refresh_token as token_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services.llm_usage import WINDOW
from src.database.models import LLMRequestLog
from src.services.storage import PrivateStorage
from src.shared import notification_texts as texts
from src.shared.plans import PLANS

log = logging.getLogger(__name__)


async def purge_quota_log() -> int:
    """Quota rows older than the rolling window (plus a day of margin) count for nothing."""
    async with SessionLocal() as db:
        result = await db.execute(
            delete(LLMRequestLog).where(LLMRequestLog.created_at < datetime.now(UTC) - WINDOW * 2)
        )
        await db.commit()
        return cast(CursorResult, result).rowcount or 0


async def _purge_auth_codes() -> int:
    async with SessionLocal() as db:
        return await auth_code_db.purge_expired(db)


async def _purge_monitoring() -> int:
    async with SessionLocal() as db:
        return await monitoring_db.purge(db)


async def _purge_notifications() -> int:
    async with SessionLocal() as db:
        return await notification_db.purge_old(db)


async def notify_trials_ending() -> int:
    """One notice per trial, two days before access ends (deduplicated, so reruns are harmless)."""
    sent = 0
    async with SessionLocal() as db:
        for sub in await billing_db.trials_ending(db, timedelta(days=2)):
            sent += await notification_db.notify(
                db, sub.user_id, dedupe_key=f"trial_end:{sub.subscription_id}",
                **texts.trial_ending(PLANS[sub.plan]["name"], sub.access_until),
            )  # fmt: skip
    return sent


async def purge_trainer_documents(storage: PrivateStorage | None) -> int:
    """ID images and numbers 30 days after the decision; unsent drafts after a day (rows and files)."""
    async with SessionLocal() as db:
        keys = await trainer_db.purge_expired(db, timedelta(days=get_settings().id_document_retention_days))
    if storage is not None:
        for key in keys:
            storage.delete(key)
    return len(keys)


async def complete_bookings() -> int:
    async with SessionLocal() as db:
        return await booking_db.complete_ended(db)


async def group_classes() -> int:
    """Cancel classes below their minimum two hours before the start (members notified); finish past ones."""
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        canceled = await classes_db.cancel_under_minimum(db, now)
        for cls, members in canceled:
            for m in members:
                await notification_db.notify(db, m, dedupe_key=f"class_cancel:{cls.class_id}",
                                             **texts.class_canceled(cls.title, cls.starts_at, minimum=True))  # fmt: skip
        return len(canceled) + await classes_db.finish_past(db, now)


async def run_once(storage: PrivateStorage | None = None) -> dict[str, int]:
    """Run every purge; returns rows removed per job (-1 for a job that failed). Without `storage`
    the file side of document purges is skipped (rows still go)."""

    async def trainer_documents() -> int:
        return await purge_trainer_documents(storage)

    jobs = {
        "refresh_tokens": token_db.purge_expired,
        "llm_request_logs": purge_quota_log,
        "rate_limit_hits": rate_limit_db.purge,
        "auth_codes": _purge_auth_codes,
        "monitoring": _purge_monitoring,
        "notifications": _purge_notifications,
        "trial_notices": notify_trials_ending,
        "trainer_documents": trainer_documents,
        "bookings": complete_bookings,
        "group_classes": group_classes,
    }
    removed: dict[str, int] = {}
    for name, job in jobs.items():
        try:
            removed[name] = await job()
        except Exception:
            log.exception("Housekeeping job failed", extra={"job": name})
            removed[name] = -1
    if any(n > 0 for n in removed.values()):
        log.info("Housekeeping removed rows: %s", {k: v for k, v in removed.items() if v > 0})
    return removed
