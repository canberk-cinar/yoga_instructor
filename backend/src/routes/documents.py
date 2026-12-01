from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.auth.dependencies import require_admin
from src.database.db_services import document as document_db
from src.database.models import DocStatus, PostureGroup
from src.routes.deps import DbDep
from src.schemas.common import Page
from src.schemas.document import DocumentOut
from src.shared.errors import NotFoundError

router = APIRouter(prefix="/api/v1/documents", tags=["documents"], dependencies=[Depends(require_admin)])


def _to_read(row: tuple) -> DocumentOut:
    doc, chunk_count, asset_count = row
    return DocumentOut.model_validate(doc).model_copy(update={"chunk_count": chunk_count, "asset_count": asset_count})


@router.get("", response_model=Page[DocumentOut])
async def list_documents(
    db: DbDep,
    posture_group: PostureGroup | None = None,
    status: DocStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DocumentOut]:
    rows, total = await document_db.list_documents(
        db, posture_group=posture_group, status=status, limit=limit, offset=offset
    )
    return Page(items=[_to_read(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(db: DbDep, document_id: uuid.UUID) -> DocumentOut:
    row = await document_db.get_document(db, document_id)
    if row is None:
        raise NotFoundError(f"Document {document_id} not found")
    return _to_read(row)
