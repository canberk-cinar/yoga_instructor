"""Gyms from OpenStreetMap (© OpenStreetMap contributors, ODbL), for the Explore map."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from src.auth.dependencies import CurrentUser
from src.database.db_services import gyms as gyms_db
from src.routes.deps import DbDep
from src.schemas.booking import GymDetailOut, GymOut
from src.shared.errors import InvalidRequestError

router = APIRouter(prefix="/api/v1/gyms", tags=["gyms"])

MAX_SPAN = 1.0  # degrees per side: a city, not a country


def _bbox(raw: str | None) -> tuple[float, float, float, float] | None:
    if raw is None:
        return None
    try:
        s, w, n, e = (float(x) for x in raw.split(","))
    except ValueError:
        raise InvalidRequestError("bbox = south,west,north,east") from None
    if not (-90 <= s < n <= 90 and -180 <= w < e <= 180) or n - s > MAX_SPAN or e - w > MAX_SPAN:
        raise InvalidRequestError("bbox is invalid or too large")
    return s, w, n, e


@router.get("", response_model=list[GymOut])
async def list_gyms(
    _: CurrentUser,
    db: DbDep,
    bbox: str | None = Query(default=None, max_length=80, description="south,west,north,east"),
    city: str | None = Query(default=None, max_length=80),
    q: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[GymOut]:
    if bbox is None and not city and not q:
        raise InvalidRequestError("Give a bbox, a city or a search text")
    rows = await gyms_db.search(db, bbox=_bbox(bbox), city=city, q=q, limit=limit)
    counts = await gyms_db.trainer_counts(db, [g.gym_id for g in rows])
    out = []
    for g in rows:
        item = GymOut.model_validate(g)
        item.trainers = counts.get(g.gym_id, 0)
        out.append(item)
    return out


@router.get("/{gym_id}", response_model=GymDetailOut)
async def get_gym(_: CurrentUser, db: DbDep, gym_id: uuid.UUID) -> GymDetailOut:
    g = await gyms_db.get(db, gym_id)
    ids = await gyms_db.trainers_at(db, gym_id)
    out = GymDetailOut.model_validate(g)
    out.trainer_ids, out.trainers = ids, len(ids)
    return out
