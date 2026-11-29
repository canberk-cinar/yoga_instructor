"""Queries on `documents`. Returns ORM rows / tuples; no business rules."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Asset, Chunk, DocStatus, Document, PostureGroup


def _counts():
    chunk_count = (
        select(func.count())
        .where(Chunk.document_id == Document.document_id, Chunk.is_active.is_(True))
        .correlate(Document)
        .scalar_subquery()
    )
    asset_count = (
        select(func.count())
        .where(Asset.document_id == Document.document_id)
        .correlate(Document)
        .scalar_subquery()
    )
    return chunk_count.label("chunk_count"), asset_count.label("asset_count")


async def list_documents(
    session: AsyncSession,
    *,
    posture_group: PostureGroup | None,
    status: DocStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[Document, int, int]], int]:
    """Documents with their active chunk count and asset count, plus the total."""
    where = []
    if posture_group is not None:
        where.append(Document.posture_group == posture_group)
    if status is not None:
        where.append(Document.status == status)

    chunk_count, asset_count = _counts()
    rows = await session.execute(
        select(Document, chunk_count, asset_count)
        .where(*where)
        .order_by(Document.book_page_start.nulls_first(), Document.file_path)
        .limit(limit)
        .offset(offset)
    )
    total = await session.scalar(select(func.count()).select_from(Document).where(*where))
    return [tuple(r) for r in rows.all()], total or 0


async def get_document(session: AsyncSession, document_id: uuid.UUID) -> tuple[Document, int, int] | None:
    chunk_count, asset_count = _counts()
    row = (
        await session.execute(
            select(Document, chunk_count, asset_count).where(Document.document_id == document_id)
        )
    ).first()
    return tuple(row) if row else None
