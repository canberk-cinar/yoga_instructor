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
from src.database.db_services import earnings as earnings_db
from src.database.db_services import monitoring as monitoring_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import payments as payments_db
from src.database.db_services import rate_limit as rate_limit_db
from src.database.db_services import refresh_token as token_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services.llm_usage import WINDOW
from src.database.models import LLMRequestLog
from src.services.payments import PaymentProvider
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


async def notify_paid_ending() -> int:
    """Paid periods do not renew automatically yet (W8b): one reminder three days before the end."""
    sent = 0
    async with SessionLocal() as db:
        for sub in await billing_db.paid_ending(db, timedelta(days=3)):
            sent += await notification_db.notify(
                db, sub.user_id, dedupe_key=f"paid_end:{sub.subscription_id}",
                **texts.premium_ending(PLANS[sub.plan]["name"], sub.access_until),
            )  # fmt: skip
    return sent


# --- lifecycle (every few minutes): lessons, classes, refunds --------------------------------------

PAY_DEADLINE = timedelta(hours=2)


async def complete_bookings() -> int:
    """Ended lessons complete, stale requests decline, unpaid lessons are canceled at the deadline."""
    async with SessionLocal() as db:
        n = await booking_db.complete_ended(db)
        for b in await booking_db.cancel_unpaid(db, datetime.now(UTC) + PAY_DEADLINE):
            n += 1
            for who in (b.member_id, b.trainer_id):
                await notification_db.notify(db, who, dedupe_key=f"booking_unpaid:{b.booking_id}",
                                             **texts.booking_unpaid(b.starts_at))  # fmt: skip
        return n


async def group_classes() -> int:
    """At two hours before the start: unpaid seats are released, then classes below their minimum are
    canceled (paid seats refunded in full, members notified); past classes finish."""
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        released = await classes_db.release_unpaid(db, now + PAY_DEADLINE, now)
        for cls, member in released:
            await notification_db.notify(db, member, dedupe_key=f"seat_unpaid:{cls.class_id}",
                                         **texts.seat_released(cls.title, cls.starts_at))  # fmt: skip
        canceled = await classes_db.cancel_under_minimum(db, now)
        for cls, members in canceled:
            for m in await classes_db.paid_members(db, cls.class_id) if cls.price > 0 else []:
                order = await payments_db.paid_order(db, "class", cls.class_id, m)
                if order is not None:
                    await payments_db.queue_refund(db, order, order.amount, "class below minimum")
            for m in members:
                await notification_db.notify(db, m, dedupe_key=f"class_cancel:{cls.class_id}",
                                             **texts.class_canceled(cls.title, cls.starts_at, minimum=True))  # fmt: skip
        return len(released) + len(canceled) + await classes_db.finish_past(db, now)


async def run_lifecycle(provider: PaymentProvider | None = None) -> dict[str, int]:
    """Time-critical jobs (every `lifecycle_interval_minutes`): a 2-hour rule must not wait 6 hours.
    Queued refunds are sent when a provider is given."""

    async def refunds() -> int:
        if provider is None:
            return 0
        async with SessionLocal() as db:
            return await payments_db.process_refunds(db, provider)

    async def releases() -> int:
        """Trainers' shares of lessons that took place are released by the provider (item approval)."""
        if provider is None:
            return 0
        done = 0
        async with SessionLocal() as db:
            for earning, order in await earnings_db.due_for_release(db, datetime.now(UTC)):
                if order.provider_item_id and await provider.approve(order.provider_item_id):
                    await earnings_db.mark_released(db, earning)
                    done += 1
        return done

    return await _run(
        {"bookings": complete_bookings, "group_classes": group_classes, "refunds": refunds, "releases": releases}
    )


async def _run(jobs: dict) -> dict[str, int]:
    done: dict[str, int] = {}
    for name, job in jobs.items():
        try:
            done[name] = await job()
        except Exception:
            log.exception("Housekeeping job failed", extra={"job": name})
            done[name] = -1
    if any(n > 0 for n in done.values()):
        log.info("Housekeeping: %s", {k: v for k, v in done.items() if v > 0})
    return done


async def run_once(storage: PrivateStorage | None = None) -> dict[str, int]:
    """Purges and reminders (every `housekeeping_interval_hours`); rows removed per job (-1 = failed).
    Without `storage` the file side of document purges is skipped (rows still go)."""

    async def trainer_documents() -> int:
        return await purge_trainer_documents(storage)

    async def shorts_raw() -> int:
        from src.database.db_services import shorts as shorts_db

        return await shorts_db.expire_raw(storage)

    return await _run(
        {
            "refresh_tokens": token_db.purge_expired,
            "llm_request_logs": purge_quota_log,
            "rate_limit_hits": rate_limit_db.purge,
            "auth_codes": _purge_auth_codes,
            "monitoring": _purge_monitoring,
            "notifications": _purge_notifications,
            "trial_notices": notify_trials_ending,
            "paid_notices": notify_paid_ending,
            "trainer_documents": trainer_documents,
            "shorts_raw_videos": shorts_raw,
        }
    )
