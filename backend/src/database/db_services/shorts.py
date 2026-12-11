"""Shorts studio: sources (uploaded lesson videos), clips and member consent; plus the background job
that analyses sources and renders clips with ffmpeg (job bodies own their session)."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio.to_thread
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.database.db import SessionLocal
from src.database.db_services import notifications as notifications_db
from src.database.models import Booking, Enrollment, GroupClass, ShortsClip, ShortsConsent, ShortsSource, User
from src.services import shorts
from src.services.storage import PrivateStorage
from src.shared.errors import ConflictError, InvalidRequestError, NotFoundError

log = logging.getLogger(__name__)

MAX_SOURCES = 20  # live (not expired) sources per trainer
MAX_CLIPS = 200


def prefix(owner_id: uuid.UUID) -> str:
    """Under the trainer's folder: account deletion already removes `trainer/<user>`."""
    return f"trainer/{owner_id}/shorts"


# --- sources ----------------------------------------------------------------------------------


async def create_source(db: AsyncSession, owner_id: uuid.UUID, *, title: str, key: str, size: int) -> ShortsSource:
    live = await db.scalar(
        select(func.count()).select_from(ShortsSource)
        .where(ShortsSource.owner_id == owner_id, ShortsSource.status != "expired")
    )  # fmt: skip
    if (live or 0) >= MAX_SOURCES:
        raise ConflictError("shorts_source_limit")
    days = get_settings().shorts_raw_retention_days
    row = ShortsSource(owner_id=owner_id, title=title, storage_key=key, size_bytes=size,
                       raw_expires_at=datetime.now(UTC) + timedelta(days=days))  # fmt: skip
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def sources(db: AsyncSession, owner_id: uuid.UUID) -> list[ShortsSource]:
    rows = await db.scalars(
        select(ShortsSource).where(ShortsSource.owner_id == owner_id).order_by(ShortsSource.created_at.desc())
    )
    return list(rows.all())


async def own_source(db: AsyncSession, owner_id: uuid.UUID, source_id: uuid.UUID) -> ShortsSource:
    row = await db.scalar(
        select(ShortsSource).where(ShortsSource.source_id == source_id, ShortsSource.owner_id == owner_id)
    )
    if row is None:
        raise NotFoundError("Unknown video")
    return row


async def delete_source(db: AsyncSession, owner_id: uuid.UUID, source_id: uuid.UUID) -> str | None:
    """Removes the row (clips stay); returns the raw file key to delete. Commits."""
    row = await own_source(db, owner_id, source_id)
    key = row.storage_key
    await db.delete(row)
    await db.commit()
    return key


async def source_key(db: AsyncSession, source_id: uuid.UUID) -> str | None:
    return await db.scalar(select(ShortsSource.storage_key).where(ShortsSource.source_id == source_id))


# --- clips ------------------------------------------------------------------------------------


async def create_clip(
    db: AsyncSession, owner_id: uuid.UUID, source_id: uuid.UUID, fields: dict[str, Any]
) -> ShortsClip:
    src = await own_source(db, owner_id, source_id)
    if src.status != "ready" or src.storage_key is None:
        raise ConflictError("shorts_source_not_ready")
    if fields["end_s"] > (src.duration_s or 0) + 0.5:
        raise InvalidRequestError("The clip ends after the video")
    count = await db.scalar(select(func.count()).select_from(ShortsClip).where(ShortsClip.owner_id == owner_id))
    if (count or 0) >= MAX_CLIPS:
        raise ConflictError("shorts_clip_limit")
    row = ShortsClip(owner_id=owner_id, source_id=source_id, **fields)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def clips(db: AsyncSession, owner_id: uuid.UUID) -> list[tuple[ShortsClip, dict[str, int]]]:
    rows = list((await db.scalars(
        select(ShortsClip).where(ShortsClip.owner_id == owner_id).order_by(ShortsClip.created_at.desc())
    )).all())  # fmt: skip
    counts = await consent_counts(db, [c.clip_id for c in rows])
    return [(c, counts.get(c.clip_id, {})) for c in rows]


async def own_clip(db: AsyncSession, owner_id: uuid.UUID, clip_id: uuid.UUID) -> ShortsClip:
    row = await db.scalar(select(ShortsClip).where(ShortsClip.clip_id == clip_id, ShortsClip.owner_id == owner_id))
    if row is None:
        raise NotFoundError("Unknown clip")
    return row


async def consent_counts(db: AsyncSession, clip_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    if not clip_ids:
        return {}
    out: dict[uuid.UUID, dict[str, int]] = {}
    rows = await db.execute(
        select(ShortsConsent.clip_id, ShortsConsent.status, func.count())
        .where(ShortsConsent.clip_id.in_(clip_ids)).group_by(ShortsConsent.clip_id, ShortsConsent.status)
    )  # fmt: skip
    for clip_id, status, n in rows.all():
        out.setdefault(clip_id, {})[status] = n
    return out


def publishable(clip: ShortsClip, counts: dict[str, int]) -> bool:
    """Ready, and either the trainer alone appears or every requested member approved (a deleted
    member's row is gone, so the approved count falls short and the clip stays private)."""
    if clip.status != "ready":
        return False
    if clip.solo:
        return True
    return clip.consents_requested > 0 and counts.get("approved", 0) == clip.consents_requested


async def set_portfolio(db: AsyncSession, owner_id: uuid.UUID, clip_id: uuid.UUID, on: bool) -> ShortsClip:
    clip = await own_clip(db, owner_id, clip_id)
    if on:
        counts = (await consent_counts(db, [clip_id])).get(clip_id, {})
        if not publishable(clip, counts):
            raise ConflictError("shorts_consent_missing")
    clip.portfolio = on
    await db.commit()
    await db.refresh(clip)
    return clip


async def delete_clip(db: AsyncSession, owner_id: uuid.UUID, clip_id: uuid.UUID) -> str | None:
    clip = await own_clip(db, owner_id, clip_id)
    key = clip.storage_key
    await db.delete(clip)
    await db.commit()
    return key


async def clip_key(db: AsyncSession, clip_id: uuid.UUID) -> str | None:
    return await db.scalar(select(ShortsClip.storage_key).where(ShortsClip.clip_id == clip_id))


async def portfolio(db: AsyncSession, trainer_id: uuid.UUID) -> list[ShortsClip]:
    """Public portfolio clips: flagged and still publishable."""
    rows = list((await db.scalars(
        select(ShortsClip).where(ShortsClip.owner_id == trainer_id, ShortsClip.portfolio.is_(True),
                                 ShortsClip.status == "ready").order_by(ShortsClip.created_at.desc()).limit(12)
    )).all())  # fmt: skip
    counts = await consent_counts(db, [c.clip_id for c in rows])
    return [c for c in rows if publishable(c, counts.get(c.clip_id, {}))]


# --- consent ----------------------------------------------------------------------------------


async def students(db: AsyncSession, trainer_id: uuid.UUID) -> list[tuple[uuid.UUID, str]]:
    """Members who had a lesson or a class seat with the trainer: the only people a consent can go to."""
    booked = select(Booking.member_id.label("m")).where(
        Booking.trainer_id == trainer_id, Booking.status.in_(("confirmed", "completed"))
    )
    seated = (
        select(Enrollment.member_id.label("m")).join(GroupClass, GroupClass.class_id == Enrollment.class_id)
        .where(GroupClass.trainer_id == trainer_id, Enrollment.status == "enrolled")
    )  # fmt: skip
    ids = booked.union(seated).subquery()
    rows = await db.execute(select(User.user_id, User.display_name).where(User.user_id.in_(select(ids.c.m))))
    return sorted(((u, n or "Üye") for u, n in rows.all()), key=lambda r: r[1].casefold())


async def request_consents(
    db: AsyncSession, owner_id: uuid.UUID, clip_id: uuid.UUID, member_ids: set[uuid.UUID]
) -> ShortsClip:
    """Asks the members who appear in the clip. Only the trainer's students; replaces an earlier request. Commits."""
    clip = await own_clip(db, owner_id, clip_id)
    allowed = {m for m, _ in await students(db, owner_id)}
    if not member_ids or not member_ids <= allowed:
        raise InvalidRequestError("Consent can only be asked from your students")
    await db.execute(
        delete(ShortsConsent).where(ShortsConsent.clip_id == clip_id, ShortsConsent.member_id.not_in(member_ids))
    )
    existing = set((await db.scalars(select(ShortsConsent.member_id).where(ShortsConsent.clip_id == clip_id))).all())
    for m in member_ids - existing:
        db.add(ShortsConsent(clip_id=clip_id, member_id=m))
    clip.solo = False
    clip.consents_requested = len(member_ids)
    clip.portfolio = False
    await db.commit()
    for m in member_ids - existing:
        await notifications_db.notify(
            db, m, type="consent", title="Videoda görünmen için onay isteniyor",
            body=f"Hocan \"{clip.title}\" kısa videosunda yer alman için onayını istiyor. İzleyip karar verebilirsin.",
            link="/consents/shorts", dedupe_key=f"shorts:{clip_id}",
        )  # fmt: skip
    await db.refresh(clip)
    return clip


async def my_requests(db: AsyncSession, member_id: uuid.UUID) -> list[tuple[ShortsConsent, ShortsClip, str]]:
    from src.database.models import TrainerProfile

    rows = await db.execute(
        select(ShortsConsent, ShortsClip, TrainerProfile.display_name)
        .join(ShortsClip, ShortsClip.clip_id == ShortsConsent.clip_id)
        .outerjoin(TrainerProfile, TrainerProfile.user_id == ShortsClip.owner_id)
        .where(ShortsConsent.member_id == member_id).order_by(ShortsConsent.created_at.desc())
    )  # fmt: skip
    return [(c, clip, name or "") for c, clip, name in rows.all()]


async def decide(db: AsyncSession, member_id: uuid.UUID, consent_id: uuid.UUID, approve: bool) -> ShortsConsent:
    """Approve or decline; a later decline withdraws it (the clip leaves the portfolio). Commits."""
    row = await db.scalar(
        select(ShortsConsent).where(ShortsConsent.consent_id == consent_id, ShortsConsent.member_id == member_id)
    )
    if row is None:
        raise NotFoundError("Unknown request")
    row.status = "approved" if approve else "declined"
    row.decided_at = datetime.now(UTC)
    if not approve:
        await db.execute(update(ShortsClip).where(ShortsClip.clip_id == row.clip_id).values(portfolio=False))
    await db.commit()
    await db.refresh(row)
    clip = await db.get(ShortsClip, row.clip_id)
    if clip is not None:
        await notifications_db.notify(
            db, clip.owner_id, type="consent",
            title="Video onayı " + ("verildi" if approve else "verilmedi"),
            body=f"\"{clip.title}\" için bir öğrencin " + ("onay verdi." if approve else "onay vermedi; video gizli kalır."),
            link="/trainer/studio?tab=shorts",
        )  # fmt: skip
    return row


async def consent_clip_key(db: AsyncSession, member_id: uuid.UUID, clip_id: uuid.UUID) -> bool:
    found = await db.scalar(
        select(ShortsConsent.consent_id).where(ShortsConsent.clip_id == clip_id, ShortsConsent.member_id == member_id)
    )
    return found is not None


# --- background job ---------------------------------------------------------------------------


async def reset_in_flight() -> int:
    """After a restart: work that was running is queued again (single worker process)."""
    async with SessionLocal() as db:
        a = await db.execute(update(ShortsSource).where(ShortsSource.status == "analyzing").values(status="uploaded"))
        b = await db.execute(update(ShortsClip).where(ShortsClip.status == "rendering").values(status="queued"))
        await db.commit()
    return int(getattr(a, "rowcount", 0) or 0) + int(getattr(b, "rowcount", 0) or 0)


async def _claim(model: Any, pk: Any, src_status: str, dst_status: str) -> Any:
    async with SessionLocal() as db:
        ident = await db.scalar(
            select(pk)
            .where(model.status == src_status)
            .order_by(model.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if ident is None:
            return None
        await db.execute(update(model).where(pk == ident).values(status=dst_status))
        await db.commit()
        return await db.get(model, ident)


async def analyse_next(storage: PrivateStorage) -> bool:
    """Analyses the oldest uploaded source. Returns False when there was nothing to do."""
    src = await _claim(ShortsSource, ShortsSource.source_id, "uploaded", "analyzing")
    if src is None:
        return False
    settings = get_settings()
    values: dict[str, Any]
    try:
        path = storage.local_path(src.storage_key)
        info = await anyio.to_thread.run_sync(shorts.probe, path, settings.ffprobe_path)
        if info.duration > settings.shorts_max_seconds:
            raise ValueError("too long")
        motion, loud = await anyio.to_thread.run_sync(shorts.signals, path, settings.ffmpeg_path)
        picks = shorts.pick_highlights(motion, loud)
        values = {"status": "ready", "duration_s": info.duration, "error": None,
                  "highlights": [{"start": h.start, "end": h.end, "score": h.score, "reason": h.reason} for h in picks]}  # fmt: skip
    except Exception as exc:  # a bad upload must not stop the queue
        log.warning("Shorts analysis failed", extra={"source": str(src.source_id), "error": str(exc)[:200]})
        values = {"status": "failed", "error": "video_unreadable" if isinstance(exc, ValueError) else "analysis_failed"}
    async with SessionLocal() as db:
        await db.execute(update(ShortsSource).where(ShortsSource.source_id == src.source_id).values(**values))
        await db.commit()
    return True


async def render_next(storage: PrivateStorage, workdir: Path) -> bool:
    clip = await _claim(ShortsClip, ShortsClip.clip_id, "queued", "rendering")
    if clip is None:
        return False
    settings = get_settings()
    async with SessionLocal() as db:
        raw = await source_key(db, clip.source_id) if clip.source_id else None
    values: dict[str, Any]
    try:
        if raw is None:
            raise ValueError("source gone")
        workdir.mkdir(parents=True, exist_ok=True)
        out = workdir / f"{clip.clip_id}.mp4"
        font = shorts.find_font(settings.shorts_font_path)
        opts = {"start": clip.start_s, "end": clip.end_s, "hook": clip.hook, "caption": clip.caption,
                "style": clip.style, "audio": clip.audio, "ffmpeg": settings.ffmpeg_path}  # fmt: skip
        try:
            await anyio.to_thread.run_sync(
                shorts.render, shorts.render_args(storage.local_path(raw), out, font=font, **opts)
            )
        except RuntimeError:
            if font is None:
                raise
            # an ffmpeg build without drawtext: the clip still comes out, without the text
            log.warning("Shorts text overlay failed; rendering without text", extra={"clip": str(clip.clip_id)})
            await anyio.to_thread.run_sync(
                shorts.render, shorts.render_args(storage.local_path(raw), out, font=None, **opts)
            )
        key = f"{prefix(clip.owner_id)}/clips/{clip.clip_id}.mp4"
        storage.put_file(key, out)
        values = {"status": "ready", "storage_key": key, "error": None}
    except Exception as exc:
        log.warning("Shorts render failed", extra={"clip": str(clip.clip_id), "error": str(exc)[:200]})
        values = {"status": "failed", "error": "source_missing" if isinstance(exc, ValueError) else "render_failed"}
    async with SessionLocal() as db:
        await db.execute(update(ShortsClip).where(ShortsClip.clip_id == clip.clip_id).values(**values))
        await db.commit()
    return True


async def run_once(storage: PrivateStorage, workdir: Path) -> int:
    """Drains the queues (analyses first: they unlock the editor). Returns jobs done."""
    done = 0
    while await analyse_next(storage):
        done += 1
    while await render_next(storage, workdir):
        done += 1
    return done


async def expire_raw(storage: PrivateStorage | None) -> int:
    """Deletes raw lesson videos after the retention period (clips stay). Housekeeping."""
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        rows = (await db.execute(
            select(ShortsSource.source_id, ShortsSource.storage_key)
            .where(ShortsSource.raw_expires_at <= now, ShortsSource.storage_key.is_not(None),
                   ShortsSource.status != "analyzing")
        )).all()  # fmt: skip
        if not rows:
            return 0
        await db.execute(
            update(ShortsSource).where(ShortsSource.source_id.in_([r[0] for r in rows]))
            .values(storage_key=None, status="expired", highlights=[])
        )  # fmt: skip
        await db.commit()
    if storage is not None:
        for _, key in rows:
            if key:
                storage.delete(key)
    return len(rows)
