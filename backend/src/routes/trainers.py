"""Published trainer portfolios, for signed-in members."""

from __future__ import annotations

import uuid

import anyio
from fastapi import APIRouter, Query, Response

from src.auth.dependencies import CurrentUser
from src.database.db_services import trainer as trainer_db
from src.routes.deps import DbDep, StorageDep
from src.routes.trainer import profile_out
from src.schemas.trainer import TrainerProfileOut
from src.services.trainers import unknown_branches
from src.shared.errors import InvalidRequestError, NotFoundError

router = APIRouter(prefix="/api/v1/trainers", tags=["trainer"])


@router.get("", response_model=list[TrainerProfileOut])
async def list_trainers(
    _: CurrentUser,
    db: DbDep,
    branch: str | None = Query(default=None, max_length=60),
    city: str | None = Query(default=None, max_length=60),
    limit: int = Query(default=24, ge=1, le=60),
    offset: int = Query(default=0, ge=0),
) -> list[TrainerProfileOut]:
    if branch and unknown_branches([branch]):
        raise InvalidRequestError("Unknown expertise")
    rows = await trainer_db.published(db, branch=branch, city=city, limit=limit, offset=offset)
    return [await profile_out(db, r.user_id) for r in rows]


async def _visible(db, viewer: uuid.UUID, trainer_id: uuid.UUID):
    prof = await trainer_db.profile(db, trainer_id)
    if prof is None or (not prof.published and viewer != trainer_id):
        raise NotFoundError("Unknown trainer")
    return prof


@router.get("/{trainer_id}", response_model=TrainerProfileOut)
async def get_trainer(user: CurrentUser, db: DbDep, trainer_id: uuid.UUID) -> TrainerProfileOut:
    """A published portfolio (an unpublished one only to its owner, for the preview)."""
    await _visible(db, user.user_id, trainer_id)
    return await profile_out(db, trainer_id)


@router.get("/{trainer_id}/photo", response_class=Response)
async def trainer_photo(user: CurrentUser, db: DbDep, storage: StorageDep, trainer_id: uuid.UUID) -> Response:
    prof = await _visible(db, user.user_id, trainer_id)
    if prof.photo_key is None:
        raise NotFoundError("No photo")
    try:
        data = await anyio.to_thread.run_sync(storage.get, prof.photo_key)
    except FileNotFoundError:  # a row whose file is gone (restored backup, moved storage): no photo
        raise NotFoundError("No photo") from None
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})
