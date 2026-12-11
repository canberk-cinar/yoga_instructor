"""Shorts studio (W9b): upload a lesson video, get suggested moments, cut 9:16 clips; members who appear
approve or decline. Media is served through short-lived signed links (a <video> cannot send a token)."""

from __future__ import annotations

import time
import uuid
from typing import Annotated, Literal

import anyio.to_thread
from fastapi import APIRouter, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from src.auth.dependencies import CurrentUser
from src.config import get_settings
from src.database.db_services import shorts as shorts_db
from src.database.db_services import trainer as trainer_db
from src.database.models import ShortsClip, ShortsSource
from src.routes.deps import DbDep, StorageDep, rate_limit
from src.schemas.shorts import (
    ClipIn,
    ClipOut,
    ConsentAskIn,
    ConsentCounts,
    ConsentRequestOut,
    DecideIn,
    PortfolioIn,
    SourceOut,
    StudentOut,
)
from src.services import shorts
from src.shared.errors import ForbiddenError, InvalidRequestError, NotFoundError, ServiceUnavailableError

router = APIRouter(prefix="/api/v1", tags=["shorts"])

LINK_TTL = 2 * 3600
Kind = Literal["src", "clip", "dl"]


def media_url(kind: Kind, ident: uuid.UUID) -> str:
    exp = int(time.time()) + LINK_TTL
    sig = shorts.sign(kind, str(ident), exp, get_settings().jwt_secret_key.get_secret_value())
    return f"/api/v1/media/shorts/{kind}/{ident}?exp={exp}&sig={sig}"


async def _trainer(db, user) -> None:
    if await trainer_db.profile(db, user.user_id) is None:
        raise ForbiddenError("trainer_only")


def source_out(row: ShortsSource) -> SourceOut:
    o = SourceOut.model_validate(row)
    if row.storage_key is not None and row.status == "ready":
        o.preview_url = media_url("src", row.source_id)
    return o


def clip_out(row: ShortsClip, counts: dict[str, int]) -> ClipOut:
    o = ClipOut.model_validate(row)
    o.consents = ConsentCounts(**counts)
    o.publishable = shorts_db.publishable(row, counts)
    if row.status == "ready":
        o.video_url = media_url("clip", row.clip_id)
        if o.publishable:
            o.download_url = media_url("dl", row.clip_id)
    return o


# --- sources ----------------------------------------------------------------------------------


@router.post("/trainer/shorts/sources", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED,
             dependencies=[rate_limit("shorts_upload", "10/hour")])  # fmt: skip
async def upload(
    user: CurrentUser,
    db: DbDep,
    storage: StorageDep,
    file: Annotated[UploadFile, File(description="MP4, MOV or WebM lesson video, at most 500 MB")],
    title: Annotated[str, Form(min_length=2, max_length=120)],
) -> SourceOut:
    """Stored privately; analysed in the background (status uploaded → analyzing → ready/failed)."""
    await _trainer(db, user)
    settings = get_settings()
    if not shorts.available(settings.ffmpeg_path):
        raise ServiceUnavailableError("video_processing_unavailable")
    tmp_dir = settings.storage_dir / "tmp" / "shorts"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    source_id = uuid.uuid4()
    tmp = tmp_dir / f"{source_id}.upload"
    size = 0
    try:
        head = await file.read(16)
        kind = shorts.sniff_video(head)
        if kind is None:
            raise InvalidRequestError("Upload an MP4, MOV or WebM video")
        with tmp.open("wb") as out:
            out.write(head)
            size = len(head)
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.shorts_max_bytes:
                    raise InvalidRequestError("The video is larger than 500 MB")
                out.write(chunk)
        key = f"{shorts_db.prefix(user.user_id)}/raw/{source_id}.{kind}"
        await anyio.to_thread.run_sync(storage.put_file, key, tmp)
    finally:
        tmp.unlink(missing_ok=True)
    try:
        row = await shorts_db.create_source(db, user.user_id, title=title.strip(), key=key, size=size)
    except Exception:
        storage.delete(key)
        raise
    return source_out(row)


@router.get("/trainer/shorts/sources", response_model=list[SourceOut])
async def list_sources(user: CurrentUser, db: DbDep) -> list[SourceOut]:
    await _trainer(db, user)
    return [source_out(r) for r in await shorts_db.sources(db, user.user_id)]


@router.get("/trainer/shorts/sources/{source_id}", response_model=SourceOut)
async def get_source(user: CurrentUser, db: DbDep, source_id: uuid.UUID) -> SourceOut:
    return source_out(await shorts_db.own_source(db, user.user_id, source_id))


@router.delete("/trainer/shorts/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(user: CurrentUser, db: DbDep, storage: StorageDep, source_id: uuid.UUID) -> None:
    key = await shorts_db.delete_source(db, user.user_id, source_id)
    if key:
        await anyio.to_thread.run_sync(storage.delete, key)


# --- clips ------------------------------------------------------------------------------------


@router.post("/trainer/shorts/sources/{source_id}/clips", response_model=ClipOut, status_code=status.HTTP_202_ACCEPTED,
             dependencies=[rate_limit("shorts_clip", "60/hour")])  # fmt: skip
async def create_clip(user: CurrentUser, db: DbDep, source_id: uuid.UUID, body: ClipIn) -> ClipOut:
    """Rendered in the background (queued → rendering → ready). Members who appear are asked at once."""
    await _trainer(db, user)
    fields = body.model_dump(exclude={"member_ids"})
    row = await shorts_db.create_clip(db, user.user_id, source_id, fields)
    if body.member_ids:
        try:
            row = await shorts_db.request_consents(db, user.user_id, row.clip_id, set(body.member_ids))
        except InvalidRequestError:
            await shorts_db.delete_clip(db, user.user_id, row.clip_id)
            raise
    counts = (await shorts_db.consent_counts(db, [row.clip_id])).get(row.clip_id, {})
    return clip_out(row, counts)


@router.get("/trainer/shorts/clips", response_model=list[ClipOut])
async def list_clips(user: CurrentUser, db: DbDep) -> list[ClipOut]:
    await _trainer(db, user)
    return [clip_out(c, n) for c, n in await shorts_db.clips(db, user.user_id)]


@router.patch("/trainer/shorts/clips/{clip_id}", response_model=ClipOut)
async def set_portfolio(user: CurrentUser, db: DbDep, clip_id: uuid.UUID, body: PortfolioIn) -> ClipOut:
    row = await shorts_db.set_portfolio(db, user.user_id, clip_id, body.portfolio)
    return clip_out(row, (await shorts_db.consent_counts(db, [clip_id])).get(clip_id, {}))


@router.post("/trainer/shorts/clips/{clip_id}/consents", response_model=ClipOut)
async def ask_consent(user: CurrentUser, db: DbDep, clip_id: uuid.UUID, body: ConsentAskIn) -> ClipOut:
    row = await shorts_db.request_consents(db, user.user_id, clip_id, set(body.member_ids))
    return clip_out(row, (await shorts_db.consent_counts(db, [clip_id])).get(clip_id, {}))


@router.delete("/trainer/shorts/clips/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_clip(user: CurrentUser, db: DbDep, storage: StorageDep, clip_id: uuid.UUID) -> None:
    key = await shorts_db.delete_clip(db, user.user_id, clip_id)
    if key:
        await anyio.to_thread.run_sync(storage.delete, key)


@router.get("/trainer/shorts/students", response_model=list[StudentOut])
async def students(user: CurrentUser, db: DbDep) -> list[StudentOut]:
    """Members who had a lesson or class with you: who you can ask for consent."""
    await _trainer(db, user)
    return [StudentOut(user_id=u, name=n) for u, n in await shorts_db.students(db, user.user_id)]


# --- member side ------------------------------------------------------------------------------


@router.get("/shorts/consents", response_model=list[ConsentRequestOut])
async def my_requests(user: CurrentUser, db: DbDep) -> list[ConsentRequestOut]:
    return [
        ConsentRequestOut(
            consent_id=c.consent_id,
            clip_id=clip.clip_id,
            clip_title=clip.title,
            trainer_name=name,
            status=c.status,
            created_at=c.created_at,
            video_url=media_url("clip", clip.clip_id) if clip.status == "ready" else None,
        )
        for c, clip, name in await shorts_db.my_requests(db, user.user_id)
    ]


@router.post("/shorts/consents/{consent_id}", response_model=ConsentRequestOut)
async def decide(user: CurrentUser, db: DbDep, consent_id: uuid.UUID, body: DecideIn) -> ConsentRequestOut:
    await shorts_db.decide(db, user.user_id, consent_id, body.approve)
    for c, clip, name in await shorts_db.my_requests(db, user.user_id):
        if c.consent_id == consent_id:
            return ConsentRequestOut(consent_id=c.consent_id, clip_id=clip.clip_id, clip_title=clip.title,
                                     trainer_name=name, status=c.status, created_at=c.created_at)  # fmt: skip
    raise NotFoundError("Unknown request")


# --- media ------------------------------------------------------------------------------------


@router.get("/media/shorts/{kind}/{ident}", response_class=FileResponse)
async def media(
    db: DbDep, storage: StorageDep, kind: Kind, ident: uuid.UUID,
    exp: int = Query(), sig: str = Query(max_length=64),
) -> FileResponse:  # fmt: skip
    """No session: the signed link is the permission (issued only to whoever may see it, 2 h)."""
    if not shorts.verify(
        kind, str(ident), exp, sig, get_settings().jwt_secret_key.get_secret_value(), int(time.time())
    ):
        raise NotFoundError("Link expired")
    key = await (shorts_db.source_key(db, ident) if kind == "src" else shorts_db.clip_key(db, ident))
    if key is None:
        raise NotFoundError("Gone")
    try:
        path = await anyio.to_thread.run_sync(storage.local_path, key)
    except FileNotFoundError as exc:
        raise NotFoundError("Gone") from exc
    headers = {"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"}
    media_type = "video/webm" if key.endswith(".webm") else "video/mp4"
    if kind == "dl":
        return FileResponse(path, media_type=media_type, filename=f"forma-short-{ident}.mp4", headers=headers)
    return FileResponse(path, media_type=media_type, headers=headers)
