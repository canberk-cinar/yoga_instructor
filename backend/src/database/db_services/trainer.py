"""Trainer applications, their documents and the trainer profile an approval creates."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, literal_column, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import TrainerApplication, TrainerDocument, TrainerProfile, User
from src.shared.errors import ConflictError, InvalidRequestError, NotFoundError

ID_KINDS = ("id_front", "id_back")
DRAFT_TTL = timedelta(days=1)


class AlreadyTrainer(ConflictError):
    """The user already has a trainer profile."""


class ApplicationPending(ConflictError):
    """An application is already under review."""


def document_prefix(user_id: uuid.UUID) -> str:
    """Storage prefix of a user's trainer files (documents encrypted, profile photo plain)."""
    return f"trainer/{user_id}"


async def add_document(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    document_id: uuid.UUID,
    kind: str,
    title: str,
    content_type: str,
    size_bytes: int,
    storage_key: str,
) -> TrainerDocument:
    """A draft document (not yet attached to an application). Commits."""
    row = TrainerDocument(
        document_id=document_id, user_id=user_id, kind=kind, title=title[:120], content_type=content_type,
        size_bytes=size_bytes, storage_key=storage_key,
    )  # fmt: skip
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def own_draft(db: AsyncSession, user_id: uuid.UUID, document_id: uuid.UUID) -> TrainerDocument:
    row = await db.get(TrainerDocument, document_id)
    if row is None or row.user_id != user_id or row.application_id is not None:
        raise NotFoundError("Unknown document")
    return row


async def delete_draft(db: AsyncSession, user_id: uuid.UUID, document_id: uuid.UUID) -> str:
    """Removes a draft; returns its storage key so the caller deletes the file. Commits."""
    row = await own_draft(db, user_id, document_id)
    key = row.storage_key
    await db.delete(row)
    await db.commit()
    return key


async def profile(db: AsyncSession, user_id: uuid.UUID) -> TrainerProfile | None:
    return await db.get(TrainerProfile, user_id)


async def latest_application(db: AsyncSession, user_id: uuid.UUID) -> TrainerApplication | None:
    return await db.scalar(
        select(TrainerApplication)
        .where(TrainerApplication.user_id == user_id)
        .order_by(TrainerApplication.submitted_at.desc())
        .limit(1)
    )


async def submit(
    db: AsyncSession, user_id: uuid.UUID, *, document_ids: list[uuid.UUID], fields: dict[str, Any]
) -> TrainerApplication:
    """Sends an application with the user's draft documents: both ID sides and at least one
    certificate. Commits."""
    if await profile(db, user_id) is not None:
        raise AlreadyTrainer("You are already a trainer")
    if (await latest_application(db, user_id)) is not None and await db.scalar(
        select(TrainerApplication.application_id).where(
            TrainerApplication.user_id == user_id, TrainerApplication.status == "pending"
        )
    ):
        raise ApplicationPending("An application is already under review")
    docs = [await own_draft(db, user_id, d) for d in dict.fromkeys(document_ids)]
    kinds = [d.kind for d in docs]
    if any(k not in kinds for k in ID_KINDS) or "certificate" not in kinds:
        raise InvalidRequestError("Both sides of the ID and at least one certificate are required")
    app = TrainerApplication(user_id=user_id, **fields)
    db.add(app)
    await db.flush()
    for d in docs:
        d.application_id = app.application_id
    await db.commit()
    await db.refresh(app)
    return app


async def documents_of(db: AsyncSession, application_id: uuid.UUID) -> list[TrainerDocument]:
    rows = await db.scalars(
        select(TrainerDocument)
        .where(TrainerDocument.application_id == application_id)
        .order_by(TrainerDocument.created_at)
    )
    return list(rows.all())


async def list_applications(
    db: AsyncSession, status: str | None, limit: int, offset: int
) -> tuple[list[tuple[TrainerApplication, str]], int]:
    """(application, applicant e-mail) newest first, and the total."""
    where = [TrainerApplication.status == status] if status else []
    total = await db.scalar(select(func.count()).select_from(TrainerApplication).where(*where)) or 0
    rows = await db.execute(
        select(TrainerApplication, User.email)
        .join(User, User.user_id == TrainerApplication.user_id)
        .where(*where)
        .order_by(TrainerApplication.submitted_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(a, e) for a, e in rows.all()], total


async def get_application(db: AsyncSession, application_id: uuid.UUID) -> TrainerApplication:
    row = await db.get(TrainerApplication, application_id)
    if row is None:
        raise NotFoundError("Unknown application")
    return row


async def application_document(db: AsyncSession, application_id: uuid.UUID, document_id: uuid.UUID) -> TrainerDocument:
    row = await db.get(TrainerDocument, document_id)
    if row is None or row.application_id != application_id:
        raise NotFoundError("Unknown document")
    return row


async def decide(
    db: AsyncSession, application_id: uuid.UUID, admin_id: uuid.UUID, *, approve: bool, reason: str | None
) -> TrainerApplication:
    """Approval creates the (unpublished) profile and marks the certificates verified. Commits."""
    app = await get_application(db, application_id)
    if app.status != "pending":
        raise ConflictError("The application was already decided")
    app.status = "approved" if approve else "rejected"
    app.decision_reason = reason
    app.decided_by = admin_id
    app.decided_at = datetime.now(UTC)
    if approve:
        db.add(
            TrainerProfile(
                user_id=app.user_id, display_name=app.legal_name[:80], bio=app.bio, branches=app.branches,
                experience_years=app.experience_years, place=app.place, city=app.city,
            )
        )  # fmt: skip
        await db.execute(
            update(TrainerDocument)
            .where(TrainerDocument.application_id == app.application_id, TrainerDocument.kind == "certificate")
            .values(verified=True)
        )
    await db.commit()
    await db.refresh(app)
    return app


async def update_profile(db: AsyncSession, user_id: uuid.UUID, changes: dict[str, Any]) -> TrainerProfile:
    row = await profile(db, user_id)
    if row is None:
        raise NotFoundError("No trainer profile")
    for k, v in changes.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return row


async def published(
    db: AsyncSession, *, branch: str | None, city: str | None, limit: int, offset: int
) -> list[TrainerProfile]:
    stmt = (
        select(TrainerProfile)
        .join(User, User.user_id == TrainerProfile.user_id)
        .where(TrainerProfile.published.is_(True), User.deletion_requested_at.is_(None))
    )  # an archived account's portfolio is hidden
    if branch:
        # "yoga" matches "yoga" and "yoga:vinyasa"; the value travels as a bound jsonpath variable
        stmt = stmt.where(
            func.jsonb_path_exists(
                TrainerProfile.branches,
                literal_column("'$[*] ? (@ == $b || @ starts with $p)'::jsonpath"),
                func.jsonb_build_object("b", branch, "p", f"{branch}:"),
            )
        )
    if city:
        stmt = stmt.where(func.lower(TrainerProfile.city) == city.lower())
    rows = await db.scalars(stmt.order_by(TrainerProfile.approved_at.desc()).limit(limit).offset(offset))
    return list(rows.all())


async def certificates(db: AsyncSession, user_id: uuid.UUID) -> list[TrainerDocument]:
    """Verified certificates of an approved trainer (titles only are shown publicly)."""
    rows = await db.scalars(
        select(TrainerDocument)
        .join(TrainerApplication, TrainerApplication.application_id == TrainerDocument.application_id)
        .where(
            TrainerApplication.user_id == user_id,
            TrainerApplication.status == "approved",
            TrainerDocument.kind == "certificate",
            TrainerDocument.verified.is_(True),
        )
        .order_by(TrainerDocument.created_at)
    )
    return list(rows.all())


async def purge_expired(db: AsyncSession, id_retention: timedelta) -> list[str]:
    """Housekeeping: ID images and numbers of decided applications after the retention period, and
    unattached drafts after a day. Returns storage keys for the caller to delete. Commits."""
    now = datetime.now(UTC)
    due = select(TrainerApplication.application_id).where(
        TrainerApplication.decided_at < now - id_retention, TrainerApplication.id_purged_at.is_(None)
    )
    id_docs = select(TrainerDocument).where(TrainerDocument.application_id.in_(due), TrainerDocument.kind.in_(ID_KINDS))
    drafts = select(TrainerDocument).where(
        TrainerDocument.application_id.is_(None), TrainerDocument.created_at < now - DRAFT_TTL
    )
    keys = [d.storage_key for d in (await db.scalars(id_docs)).all()]
    keys += [d.storage_key for d in (await db.scalars(drafts)).all()]
    ids = list((await db.scalars(due)).all())
    if ids:
        await db.execute(
            delete(TrainerDocument).where(TrainerDocument.application_id.in_(ids), TrainerDocument.kind.in_(ID_KINDS))
        )
        await db.execute(
            update(TrainerApplication)
            .where(TrainerApplication.application_id.in_(ids))
            .values(national_id_enc=None, id_purged_at=now)
        )
    await db.execute(
        delete(TrainerDocument).where(
            TrainerDocument.application_id.is_(None), TrainerDocument.created_at < now - DRAFT_TTL
        )
    )
    await db.commit()
    return keys
