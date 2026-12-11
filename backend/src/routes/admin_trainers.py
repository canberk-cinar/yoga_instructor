"""Admin review of trainer applications. Documents are decrypted only here, for the reviewer."""

from __future__ import annotations

import uuid
from typing import Literal

import anyio
from fastapi import APIRouter, Query, Response

from src.auth.dependencies import CurrentUser
from src.database.db_services import admin as admin_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import trainer as trainer_db
from src.database.db_services import user as user_db
from src.routes.deps import DbDep, StorageDep, require_perm
from src.schemas.common import Page
from src.schemas.trainer import ApplicationAdminOut, ApplicationDetailOut, DecisionIn, DocumentOut
from src.services import crypto
from src.shared import notification_texts as texts

router = APIRouter(
    prefix="/api/v1/admin/trainer-applications", tags=["admin"], dependencies=[require_perm("trainer_approve")]
)


def _base(app, email: str) -> dict:
    return {
        "application_id": app.application_id, "user_id": app.user_id, "email": email, "legal_name": app.legal_name,
        "branches": app.branches, "experience_years": app.experience_years, "place": app.place, "city": app.city,
        "status": app.status, "submitted_at": app.submitted_at, "decided_at": app.decided_at,
    }  # fmt: skip


@router.get("", response_model=Page[ApplicationAdminOut])
async def list_applications(
    db: DbDep,
    status: Literal["pending", "approved", "rejected"] | None = "pending",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[ApplicationAdminOut]:
    rows, total = await trainer_db.list_applications(db, status, limit, offset)
    return Page(items=[ApplicationAdminOut(**_base(a, e)) for a, e in rows], total=total, limit=limit, offset=offset)


async def _detail(db, application_id: uuid.UUID) -> ApplicationDetailOut:
    app = await trainer_db.get_application(db, application_id)
    user = await user_db.get_by_id(db, app.user_id)
    national = crypto.decrypt(app.national_id_enc).decode() if app.national_id_enc else None
    docs = await trainer_db.documents_of(db, application_id)
    return ApplicationDetailOut(
        **_base(app, user.email if user else ""), national_id=national, bio=app.bio,
        decision_reason=app.decision_reason, documents=[DocumentOut.model_validate(d) for d in docs],
    )  # fmt: skip


@router.get("/{application_id}", response_model=ApplicationDetailOut)
async def get_application(db: DbDep, application_id: uuid.UUID) -> ApplicationDetailOut:
    return await _detail(db, application_id)


@router.get("/{application_id}/documents/{document_id}", response_class=Response)
async def open_document(db: DbDep, storage: StorageDep, application_id: uuid.UUID, document_id: uuid.UUID) -> Response:
    doc = await trainer_db.application_document(db, application_id, document_id)
    sealed = await anyio.to_thread.run_sync(storage.get, doc.storage_key)
    data = await anyio.to_thread.run_sync(crypto.decrypt, sealed)
    return Response(
        data,
        media_type=doc.content_type,
        headers={"Cache-Control": "no-store", "Content-Disposition": "inline", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{application_id}/decision", response_model=ApplicationDetailOut)
async def decide(admin: CurrentUser, db: DbDep, application_id: uuid.UUID, req: DecisionIn) -> ApplicationDetailOut:
    """Approval creates an unpublished profile; the applicant is notified either way."""
    app = await trainer_db.decide(db, application_id, admin.user_id, approve=req.approve, reason=req.reason)
    await admin_db.audit(db, admin.user_id, "trainer.approve" if req.approve else "trainer.reject", str(app.user_id),
                         {"reason": req.reason})  # fmt: skip
    note = texts.trainer_approved() if req.approve else texts.trainer_rejected(req.reason)
    await notification_db.notify(db, app.user_id, dedupe_key=f"trainer_app:{app.application_id}", **note)
    return await _detail(db, application_id)
