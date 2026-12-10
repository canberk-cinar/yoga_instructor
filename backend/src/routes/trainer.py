"""Becoming a trainer (application with encrypted documents) and the trainer's own profile."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

import anyio
from fastapi import APIRouter, File, Form, UploadFile, status

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import booking as booking_db
from src.database.db_services import gyms as gyms_db
from src.database.db_services import trainer as trainer_db
from src.routes.deps import DbDep, StorageDep, rate_limit
from src.schemas.booking import AvailabilityIn, AvailabilityOut, GymBrief, TrainerGymsIn, WeeklySlot
from src.schemas.trainer import (
    ApplicationIn,
    DocKind,
    DocumentOut,
    TrainerProfileIn,
    TrainerProfileOut,
    TrainerStatusOut,
)
from src.services import crypto
from src.services.images import InvalidImage, sanitize
from src.services.trainers import document_extension, unknown_branches, valid_national_id
from src.shared.errors import InvalidRequestError, NotFoundError

router = APIRouter(prefix="/api/v1/trainer", tags=["trainer"])


async def trainer_status(db: Any, user_id: uuid.UUID) -> TrainerStatusOut:
    prof = await trainer_db.profile(db, user_id)
    if prof is not None:
        return TrainerStatusOut(status="approved", published=prof.published)
    app = await trainer_db.latest_application(db, user_id)
    if app is None:
        return TrainerStatusOut(status="none")
    return TrainerStatusOut(
        status="pending" if app.status == "pending" else "rejected",
        reason=app.decision_reason,
        submitted_at=app.submitted_at,
    )


async def profile_out(db: Any, user_id: uuid.UUID) -> TrainerProfileOut:
    prof = await trainer_db.profile(db, user_id)
    if prof is None:
        raise NotFoundError("No trainer profile")
    out = TrainerProfileOut.model_validate(prof)
    out.has_photo = prof.photo_key is not None
    out.certificates = [c.title for c in await trainer_db.certificates(db, user_id)]
    out.rating_avg, out.rating_count, out.lessons = await booking_db.rating_summary(db, user_id)
    out.gyms = [GymBrief(gym_id=g.gym_id, name=g.name, district=g.district) for g in await gyms_db.gyms_of(db, user_id)]
    return out


def _check_branches(branches: list[str]) -> list[str]:
    bad = unknown_branches(branches)
    if bad:
        raise InvalidRequestError(f"Unknown expertise: {', '.join(bad)}")
    return list(dict.fromkeys(branches))


@router.get("/status", response_model=TrainerStatusOut)
async def my_status(user: CurrentUser, db: DbDep) -> TrainerStatusOut:
    return await trainer_status(db, user.user_id)


@router.post(
    "/application/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[rate_limit("trainer_doc", "30/hour")],
)
async def upload_document(
    user: CurrentUser,
    db: DbDep,
    storage: StorageDep,
    file: Annotated[UploadFile, File(description="PDF, JPEG or PNG, at most 10 MB")],
    kind: Annotated[DocKind, Form()],
    title: Annotated[str | None, Form(max_length=120)] = None,
) -> DocumentOut:
    """Encrypted before it is written; only admins reviewing the application can open it."""
    limit = get_settings().document_max_bytes
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise InvalidRequestError("The file is larger than 10 MB")
    ext = document_extension(file.content_type or "", raw)
    if ext is None:
        raise InvalidRequestError("Only PDF, JPEG or PNG files are accepted")
    document_id = uuid.uuid4()
    key = f"{trainer_db.document_prefix(user.user_id)}/docs/{document_id}.{ext}.enc"
    sealed = await anyio.to_thread.run_sync(crypto.encrypt, raw)
    await anyio.to_thread.run_sync(storage.put, key, sealed)
    name = (title or file.filename or kind).strip()[:120] or kind
    row = await trainer_db.add_document(
        db, user.user_id, document_id=document_id, kind=kind, title=name,
        content_type=file.content_type or "", size_bytes=len(raw), storage_key=key,
    )  # fmt: skip
    return DocumentOut.model_validate(row)


@router.delete("/application/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(user: CurrentUser, db: DbDep, storage: StorageDep, document_id: uuid.UUID) -> None:
    """Only drafts (not yet sent) can be removed."""
    key = await trainer_db.delete_draft(db, user.user_id, document_id)
    await anyio.to_thread.run_sync(storage.delete, key)


@router.post("/application", response_model=TrainerStatusOut, status_code=status.HTTP_201_CREATED)
async def apply(user: CurrentUser, db: DbDep, req: ApplicationIn) -> TrainerStatusOut:
    """Sends the application for review (1–3 business days). The ID number is stored encrypted and
    deleted with the ID images 30 days after the decision."""
    if not valid_national_id(req.national_id):
        raise InvalidRequestError("The national ID number is not valid")
    fields = {
        "legal_name": req.legal_name,
        "national_id_enc": crypto.encrypt(req.national_id.encode()),
        "branches": _check_branches(req.branches),
        "experience_years": req.experience_years,
        "bio": req.bio,
        "place": req.place,
        "city": req.city or None,
    }
    await trainer_db.submit(db, user.user_id, document_ids=req.document_ids, fields=fields)
    return await trainer_status(db, user.user_id)


@router.get("/profile", response_model=TrainerProfileOut)
async def my_profile(user: CurrentUser, db: DbDep) -> TrainerProfileOut:
    return await profile_out(db, user.user_id)


@router.patch("/profile", response_model=TrainerProfileOut)
async def edit_profile(user: CurrentUser, db: DbDep, req: TrainerProfileIn) -> TrainerProfileOut:
    changes = req.model_dump(exclude_unset=True)
    if "branches" in changes:
        changes["branches"] = _check_branches(changes["branches"])
    for k in ("display_name", "branches", "experience_years", "place", "published"):
        if k in changes and changes[k] is None:
            raise InvalidRequestError(f"{k} cannot be empty")
    await trainer_db.update_profile(db, user.user_id, changes)
    return await profile_out(db, user.user_id)


@router.put("/profile/photo", response_model=TrainerProfileOut, dependencies=[rate_limit("trainer_photo", "20/hour")])
async def set_photo(
    user: CurrentUser,
    db: DbDep,
    storage: StorageDep,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP, at most 8 MB")],
) -> TrainerProfileOut:
    """The portfolio photo: re-encoded, metadata stripped; shown to signed-in members."""
    if await trainer_db.profile(db, user.user_id) is None:
        raise NotFoundError("No trainer profile")
    limit = get_settings().photo_max_bytes
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise InvalidImage("The photo is larger than 8 MB")
    clean = await anyio.to_thread.run_sync(sanitize, raw)
    key = f"{trainer_db.document_prefix(user.user_id)}/photo.jpg"
    await anyio.to_thread.run_sync(storage.put, key, clean.data)
    await trainer_db.update_profile(db, user.user_id, {"photo_key": key})
    return await profile_out(db, user.user_id)


async def _own_profile(db, user_id: uuid.UUID):
    prof = await trainer_db.profile(db, user_id)
    if prof is None:
        raise NotFoundError("No trainer profile")
    return prof


@router.get("/availability", response_model=AvailabilityOut)
async def my_availability(user: CurrentUser, db: DbDep) -> AvailabilityOut:
    await _own_profile(db, user.user_id)
    return AvailabilityOut(
        slots=[WeeklySlot(weekday=w, minute=m) for w, m in sorted(await booking_db.weekly(db, user.user_id))]
    )


@router.put("/availability", response_model=AvailabilityOut)
async def set_availability(user: CurrentUser, db: DbDep, req: AvailabilityIn) -> AvailabilityOut:
    """The weekly grid of lesson starts (Istanbul time); repeats every week. Existing bookings stay."""
    await _own_profile(db, user.user_id)
    await booking_db.set_weekly(db, user.user_id, {(s.weekday, s.minute) for s in req.slots})
    return await my_availability(user, db)


@router.put("/gyms", response_model=TrainerProfileOut)
async def set_gyms(user: CurrentUser, db: DbDep, req: TrainerGymsIn) -> TrainerProfileOut:
    """Gyms where the trainer teaches in person (from the OpenStreetMap-based list)."""
    await _own_profile(db, user.user_id)
    await gyms_db.set_trainer_gyms(db, user.user_id, req.gym_ids)
    return await profile_out(db, user.user_id)
