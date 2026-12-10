"""Progress: weekly report, personal records, body measurements and private progress photos."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

import anyio.to_thread
from fastapi import APIRouter, File, Form, Response, UploadFile, status

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import progress as progress_db
from src.database.db_services import training as training_db
from src.routes.consent import photo_prefix
from src.routes.deps import DbDep, StorageDep, rate_limit
from src.schemas.progress import MetricIn, MetricOut, PhotoOut, Pose, RecordOut, WeekOut
from src.services.images import InvalidImage, sanitize
from src.services.training.library import load_library
from src.services.training.report import LogView, comment, records, volume, weeks

router = APIRouter(prefix="/api/v1/progress", tags=["progress"])


@router.get("/weeks", response_model=list[WeekOut])
async def weekly_report(user: CurrentUser, db: DbDep, count: int = 8, on: date | None = None) -> list[WeekOut]:
    """`count` weeks (max 26) ending with the current one, newest first, each with the coach's comment."""
    count = max(1, min(26, count))
    today = on or datetime.now(UTC).date()
    since = today - timedelta(weeks=count)
    logs = await training_db.previous_logs(db, user.user_id, before=datetime.now(UTC) + timedelta(days=1), limit=1000)
    views = [
        LogView(log.finished_at.date(), str(log.session_id) if log.session_id else None, volume(log.sets), log.rpe)
        for log in logs
        if log.finished_at.date() >= since
    ]
    planned: list[date] = []
    try:
        program = await training_db.active_program(db, user.user_id)
        planned = [s.scheduled_on for s in await training_db.sessions_of(db, program.program_id)]
    except training_db.NoProgram:
        pass
    ws = weeks(views, planned, today, count)
    out = []
    for i, w in enumerate(ws):
        text, goal = comment(w, ws[i + 1] if i + 1 < len(ws) else None)
        out.append(
            WeekOut(
                start=w.start,
                done=w.done,
                planned=w.planned,
                volume_kg=w.volume_kg,
                avg_rpe=w.avg_rpe,
                adherence=w.adherence,
                comment=text,
                goal=goal,
            )
        )
    return out


@router.get("/records", response_model=list[RecordOut])
async def personal_records(user: CurrentUser, db: DbDep) -> list[RecordOut]:
    """Best set per exercise by estimated 1RM, newest first, with the previous best."""
    logs = await training_db.previous_logs(db, user.user_id, before=datetime.now(UTC) + timedelta(days=1), limit=1000)
    lib = load_library()
    return [
        RecordOut(
            exercise=r.exercise,
            name=lib[r.exercise].tr if r.exercise in lib else r.exercise,
            load_kg=r.load_kg,
            reps=r.reps,
            on=r.on,
            e1rm=r.e1rm,
            previous_e1rm=r.previous_e1rm,
        )
        for r in records([(log.finished_at, log.sets) for log in logs])
    ]


@router.get("/body", response_model=list[MetricOut])
async def body_metrics(user: CurrentUser, db: DbDep) -> list[MetricOut]:
    return [MetricOut.model_validate(m) for m in await progress_db.metrics(db, user.user_id)]


@router.post("/body", response_model=MetricOut, status_code=status.HTTP_201_CREATED)
async def add_body_metric(user: CurrentUser, db: DbDep, req: MetricIn) -> MetricOut:
    """Health data: 409 without the health_data consent. One value per kind and day (replaces)."""
    return MetricOut.model_validate(
        await progress_db.add_metric(db, user.user_id, req.kind, req.value, req.measured_on)
    )


@router.delete("/body/{metric_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_body_metric(user: CurrentUser, db: DbDep, metric_id: uuid.UUID) -> None:
    await progress_db.delete_metric(db, user.user_id, metric_id)


@router.get("/photos", response_model=list[PhotoOut])
async def list_photos(user: CurrentUser, db: DbDep) -> list[PhotoOut]:
    return [PhotoOut.model_validate(p) for p in await progress_db.photos(db, user.user_id)]


@router.post(
    "/photos",
    response_model=PhotoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[rate_limit("photo", "20/hour")],
)
async def upload_photo(
    user: CurrentUser,
    db: DbDep,
    storage: StorageDep,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP, at most 8 MB")],
    taken_on: Annotated[date, Form()],
    pose: Annotated[Pose, Form()] = "front",
) -> PhotoOut:
    """Re-encoded to JPEG with all metadata (EXIF location, device) removed; stored privately."""
    await progress_db.check_photo_consent(db, user.user_id)
    limit = get_settings().photo_max_bytes
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise InvalidImage("The photo is larger than 8 MB")
    clean = await anyio.to_thread.run_sync(sanitize, raw)
    photo_id = uuid.uuid4()
    key = f"{photo_prefix(user.user_id)}/{photo_id}.jpg"
    await anyio.to_thread.run_sync(storage.put, key, clean.data)
    row = await progress_db.add_photo(
        db,
        user.user_id,
        photo_id=photo_id,
        taken_on=taken_on,
        pose=pose,
        key=key,
        width=clean.width,
        height=clean.height,
        size=len(clean.data),
    )
    return PhotoOut.model_validate(row)


@router.get("/photos/{photo_id}/file", response_class=Response, responses={200: {"content": {"image/jpeg": {}}}})
async def photo_file(user: CurrentUser, db: DbDep, storage: StorageDep, photo_id: uuid.UUID) -> Response:
    """Only the owner, never cached by shared caches."""
    row = await progress_db.own_photo(db, user.user_id, photo_id)
    data = await anyio.to_thread.run_sync(storage.get, row.storage_key)
    return Response(
        data,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_photo(user: CurrentUser, db: DbDep, storage: StorageDep, photo_id: uuid.UUID) -> None:
    key = await progress_db.delete_photo(db, user.user_id, photo_id)
    await anyio.to_thread.run_sync(storage.delete, key)
