"""Body measurements and progress photo records (health data: health_data consent required)."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db_services import consent as consent_db
from src.database.db_services.profile import HealthConsentRequired
from src.database.models import BodyMetric, ProgressPhoto
from src.shared.errors import NotFoundError


async def _require_consent(db: AsyncSession, user_id: uuid.UUID) -> None:
    if not await consent_db.has_scope(db, user_id, "health_data"):
        raise HealthConsentRequired("Body measurements and photos are health data: give the health-data consent first.")


async def add_metric(db: AsyncSession, user_id: uuid.UUID, kind: str, value: float, measured_on: date) -> BodyMetric:
    """One value per kind and day: a second entry on the same day replaces the first. Commits."""
    await _require_consent(db, user_id)
    await db.execute(
        delete(BodyMetric).where(
            BodyMetric.user_id == user_id, BodyMetric.kind == kind, BodyMetric.measured_on == measured_on
        )
    )
    row = BodyMetric(user_id=user_id, kind=kind, value=value, measured_on=measured_on)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def metrics(db: AsyncSession, user_id: uuid.UUID) -> list[BodyMetric]:
    rows = await db.scalars(
        select(BodyMetric).where(BodyMetric.user_id == user_id).order_by(BodyMetric.kind, BodyMetric.measured_on)
    )
    return list(rows.all())


async def delete_metric(db: AsyncSession, user_id: uuid.UUID, metric_id: uuid.UUID) -> None:
    row = await db.get(BodyMetric, metric_id)
    if row is None or row.user_id != user_id:
        raise NotFoundError("Unknown measurement")
    await db.delete(row)
    await db.commit()


async def add_photo(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    photo_id: uuid.UUID,
    taken_on: date,
    pose: str,
    key: str,
    width: int,
    height: int,
    size: int,
) -> ProgressPhoto:
    """The caller stored the file first (a crash leaves an orphan file, never a row without a file). Commits."""
    await _require_consent(db, user_id)
    row = ProgressPhoto(
        photo_id=photo_id,
        user_id=user_id,
        taken_on=taken_on,
        pose=pose,
        storage_key=key,
        width=width,
        height=height,
        size_bytes=size,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def check_photo_consent(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Checked before the upload is processed, so nothing is written without consent."""
    await _require_consent(db, user_id)


async def photos(db: AsyncSession, user_id: uuid.UUID) -> list[ProgressPhoto]:
    rows = await db.scalars(
        select(ProgressPhoto)
        .where(ProgressPhoto.user_id == user_id)
        .order_by(ProgressPhoto.taken_on, ProgressPhoto.created_at)
    )
    return list(rows.all())


async def own_photo(db: AsyncSession, user_id: uuid.UUID, photo_id: uuid.UUID) -> ProgressPhoto:
    row = await db.get(ProgressPhoto, photo_id)
    if row is None or row.user_id != user_id:
        raise NotFoundError("Unknown photo")
    return row


async def delete_photo(db: AsyncSession, user_id: uuid.UUID, photo_id: uuid.UUID) -> str:
    """Deletes the record and returns its storage key (the caller removes the file). Commits."""
    row = await own_photo(db, user_id, photo_id)
    key = row.storage_key
    await db.delete(row)
    await db.commit()
    return key
