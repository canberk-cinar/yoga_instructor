from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import NotFoundError
from src.database.models import DocStatus, Document, PostureGroup
from src.repositories import document_repo


@dataclass(slots=True, frozen=True)
class DocumentView:
    document: Document
    chunk_count: int
    asset_count: int


async def list_documents(
    session: AsyncSession,
    *,
    posture_group: PostureGroup | None,
    status: DocStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[DocumentView], int]:
    rows, total = await document_repo.list_documents(
        session, posture_group=posture_group, status=status, limit=limit, offset=offset
    )
    return [DocumentView(*r) for r in rows], total


async def get_document(session: AsyncSession, document_id: uuid.UUID) -> DocumentView:
    row = await document_repo.get_document(session, document_id)
    if row is None:
        raise NotFoundError(f"Document {document_id} not found")
    return DocumentView(*row)
