"""Gyms imported from OpenStreetMap, and which trainers teach where."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Gym, TrainerGym, TrainerProfile
from src.services.osm import GymDraft
from src.shared.errors import NotFoundError


async def upsert_osm(db: AsyncSession, drafts: list[GymDraft]) -> int:
    """Insert or refresh by OSM id (one statement per chunk). Commits."""
    now = datetime.now(UTC)
    for i in range(0, len(drafts), 500):
        rows = [
            {
                "osm_type": d.osm_type, "osm_id": d.osm_id, "name": d.name, "kind": d.kind, "address": d.address,
                "district": d.district, "city": d.city, "lat": d.lat, "lon": d.lon, "tags": d.tags,
                "source": "osm", "active": True, "imported_at": now,
            }
            for d in drafts[i : i + 500]
        ]  # fmt: skip
        stmt = insert(Gym).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_gyms_osm",
            set_={c: stmt.excluded[c] for c in ("name", "kind", "address", "district", "city", "lat", "lon", "tags",
                                                 "active", "imported_at")},
        )  # fmt: skip
        await db.execute(stmt)
    await db.commit()
    return len(drafts)


async def search(
    db: AsyncSession,
    *,
    bbox: tuple[float, float, float, float] | None,
    city: str | None,
    q: str | None,
    limit: int,
) -> list[Gym]:
    """bbox = (south, west, north, east)."""
    stmt = select(Gym).where(Gym.active.is_(True))
    if bbox:
        s, w, n, e = bbox
        stmt = stmt.where(Gym.lat.between(s, n), Gym.lon.between(w, e))
    if city:
        stmt = stmt.where(func.lower(Gym.city) == city.lower())
    if q:
        stmt = stmt.where(Gym.name.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    return list((await db.scalars(stmt.order_by(Gym.name).limit(limit))).all())


async def get(db: AsyncSession, gym_id: uuid.UUID) -> Gym:
    row = await db.get(Gym, gym_id)
    if row is None or not row.active:
        raise NotFoundError("Unknown gym")
    return row


async def trainer_counts(db: AsyncSession, gym_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Published trainers per gym."""
    if not gym_ids:
        return {}
    rows = await db.execute(
        select(TrainerGym.gym_id, func.count())
        .join(TrainerProfile, TrainerProfile.user_id == TrainerGym.trainer_id)
        .where(TrainerGym.gym_id.in_(gym_ids), TrainerProfile.published.is_(True))
        .group_by(TrainerGym.gym_id)
    )
    return {g: int(n) for g, n in rows.all()}


async def trainers_at(db: AsyncSession, gym_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await db.scalars(
        select(TrainerGym.trainer_id)
        .join(TrainerProfile, TrainerProfile.user_id == TrainerGym.trainer_id)
        .where(TrainerGym.gym_id == gym_id, TrainerProfile.published.is_(True))
    )
    return list(rows.all())


async def gyms_of(db: AsyncSession, trainer_id: uuid.UUID) -> list[Gym]:
    rows = await db.scalars(
        select(Gym).join(TrainerGym, TrainerGym.gym_id == Gym.gym_id).where(TrainerGym.trainer_id == trainer_id)
        .order_by(Gym.name)
    )  # fmt: skip
    return list(rows.all())


async def set_trainer_gyms(db: AsyncSession, trainer_id: uuid.UUID, gym_ids: list[uuid.UUID]) -> None:
    """Replaces the list (unknown ids are an error). Commits."""
    ids = list(dict.fromkeys(gym_ids))
    if ids:
        found = set((await db.scalars(select(Gym.gym_id).where(Gym.gym_id.in_(ids), Gym.active.is_(True)))).all())
        if len(found) != len(ids):
            raise NotFoundError("Unknown gym")
    await db.execute(delete(TrainerGym).where(TrainerGym.trainer_id == trainer_id))
    if ids:
        await db.execute(insert(TrainerGym).values([{"trainer_id": trainer_id, "gym_id": g} for g in ids]))
    await db.commit()
