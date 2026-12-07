"""Idempotent database writes for one parsed + chunked document.

Running the same ingest twice must leave the database exactly as after the
first run. Every write is therefore an upsert keyed by something
deterministic:

    documents      (source_id, file_path, content_sha256, pipeline_version)
    chunks         chunk_id = uuid5(source, file, section path, content hash)
    assets         (kind, sha256 of the PNG)
    chunk_assets   rebuilt for the document's chunks

One transaction per document: a failure in one file rolls back only that file.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    Asset,
    AssetKind,
    Chunk,
    ChunkAsset,
    ChunkAssetRole,
    DocStatus,
    Document,
    PostureGroup,
    Source,
)
from src.services.ingestion.chunkers.common import ChunkDraft
from src.services.ingestion.manifest import SourceFile
from src.services.ingestion.markdown import PARSER, PIPELINE_VERSION, MarkdownDocument
from src.services.ingestion.pipeline import ParsedDocument, ParsedFigure
from src.shared.errors import NotFoundError


@dataclass(slots=True)
class WriteResult:
    document_id: uuid.UUID
    chunks: int
    assets: int
    links: int
    deactivated_chunks: int
    superseded_documents: int


def figure_class(doc: ParsedDocument, fig: ParsedFigure) -> str:
    """Pose drawings vs. explanatory figures (foot bones, spine diagrams)."""
    if doc.kind == "pose" and fig.kind == "free":
        return "pose_figure"
    return "info_figure"


async def get_source(session: AsyncSession, source_id: str) -> Source:
    source = await session.get(Source, source_id)
    if source is None:
        raise NotFoundError(
            f"Source {source_id!r} not found; create it first with `python -m scripts.ingest seed-source ...`"
        )
    return source


async def _upsert_document(session: AsyncSession, **values) -> tuple[uuid.UUID, list[uuid.UUID]]:
    """Upsert on the natural key and supersede older versions of the same file. No commit."""
    stmt = (
        insert(Document)
        .values(document_id=uuid.uuid4(), status=DocStatus.active, **values)
        .on_conflict_do_update(
            constraint="uq_documents_source_id",
            set_={"status": DocStatus.active, "title": values["title"]},
        )
        .returning(Document.document_id)
    )
    document_id = (await session.execute(stmt)).scalar_one()
    superseded = await session.execute(
        update(Document)
        .where(
            Document.source_id == values["source_id"],
            Document.file_path == values["file_path"],
            Document.document_id != document_id,
            Document.status == DocStatus.active,
        )
        .values(status=DocStatus.superseded)
        .returning(Document.document_id)
    )
    return document_id, list(superseded.scalars())


async def _upsert_chunks(
    session: AsyncSession,
    source: Source,
    document_id: uuid.UUID,
    superseded_ids: list[uuid.UUID],
    drafts: list[ChunkDraft],
    *,
    posture_group: PostureGroup | None,
    language: str,
) -> int:
    """Upsert the document's chunks (unchanged ones keep their id and are re-pointed here) and
    deactivate those this run no longer produces. Returns how many were deactivated. No commit."""
    chunk_rows = [
        {
            "chunk_id": d.chunk_id,
            "document_id": document_id,
            "parent_chunk_id": d.parent_chunk_id,
            "chunk_level": d.level,
            "ordinal": d.ordinal,
            "source_id": source.source_id,
            "collection": source.collection,
            "posture_group": posture_group,
            "asana_sanskrit": d.asana_sanskrit,
            "asana_en": d.asana_en,
            "variation": d.variation,
            "section": d.section,
            "section_path": d.section_path,
            "page_start": d.page_start,
            "page_end": d.page_end,
            "language": language,
            "content": d.content,
            "content_for_embedding": d.content_for_embedding,
            "content_sha256": d.content_sha256,
            "token_count": d.token_count,
            "safety_critical": d.safety_critical,
            "metadata": d.metadata,
            "is_active": True,
        }
        for d in drafts
    ]
    if chunk_rows:
        # Core-level insert on the Table: keys are column names. (On the ORM class,
        # `Chunk.metadata` would be SQLAlchemy's MetaData object, not our column.)
        table = Chunk.__table__
        stmt = insert(table).values(chunk_rows)  # type: ignore[arg-type]  # __table__ is a Table at runtime
        updatable = {
            table.c[c]: stmt.excluded[c]
            for c in (
                "document_id",
                "parent_chunk_id",
                "chunk_level",
                "ordinal",
                "collection",
                "posture_group",
                "asana_sanskrit",
                "asana_en",
                "variation",
                "section",
                "page_start",
                "page_end",
                "content_for_embedding",
                "token_count",
                "safety_critical",
                "metadata",
                "is_active",
            )
        }
        await session.execute(stmt.on_conflict_do_update(index_elements=["chunk_id"], set_=updatable))

    new_ids = [d.chunk_id for d in drafts]
    # Chunks that this run no longer produces (chunker changed, or they belong to
    # a superseded version) are deactivated, not deleted: eval sets may reference them.
    deactivated = await session.execute(
        update(Chunk)
        .where(
            Chunk.document_id.in_([document_id, *superseded_ids]),
            Chunk.chunk_id.not_in(new_ids) if new_ids else true(),
            Chunk.is_active.is_(True),
        )
        .values(is_active=False)
        .returning(Chunk.chunk_id)
    )
    return len(list(deactivated.scalars()))


async def write_document(
    session: AsyncSession,
    source: Source,
    src: SourceFile,
    doc: ParsedDocument,
    drafts: list[ChunkDraft],
    links: list[tuple[int, list[int]]],
) -> WriteResult:
    posture_group = PostureGroup(doc.posture_group) if doc.posture_group else None
    first_page = next((p.book_page for p in doc.pages if p.book_page is not None), None)
    document_id, superseded_ids = await _upsert_document(
        session,
        source_id=source.source_id,
        file_path=doc.rel_path,
        title=_title(doc, drafts),
        posture_group=posture_group,
        book_page_start=first_page,
        page_count=doc.page_count,
        content_sha256=doc.content_sha256,
        pipeline_version=doc.pipeline_version,
        parser=doc.parser,
    )
    deactivated_count = await _upsert_chunks(
        session, source, document_id, superseded_ids, drafts, posture_group=posture_group, language="en"
    )
    new_ids = [d.chunk_id for d in drafts]

    # 4. Assets (deduplicated by PNG hash) and their links to chunks.
    asset_ids: list[uuid.UUID] = []
    for fi, fig in enumerate(doc.figures):
        linked = [drafts[i] for i in dict(links).get(fi, [])]
        owner = next((d for d in linked if d.asana_sanskrit), None)
        values = {
            "kind": AssetKind.source_figure,
            "document_id": document_id,
            "page": fig.book_page,
            "bbox": fig.bbox.model_dump(),
            "storage_path": fig.asset_path,
            "mime": "image/png",
            "sha256": fig.sha256,
            "width": fig.width,
            "height": fig.height,
            "dpi": fig.dpi,
            "labels": fig.labels,
            "caption": fig.caption,
            "figure_class": figure_class(doc, fig),
            "asana_sanskrit": owner.asana_sanskrit if owner else None,
            "variation": owner.variation if owner else None,
            "user_visible": False,
        }
        upsert = insert(Asset).values(asset_id=uuid.uuid4(), **values)
        returning = upsert.on_conflict_do_update(
            constraint="uq_assets_kind",
            set_={k: getattr(upsert.excluded, k) for k in values if k not in ("kind", "sha256")},
        ).returning(Asset.asset_id)
        asset_ids.append((await session.execute(returning)).scalar_one())

    if new_ids:
        await session.execute(delete(ChunkAsset).where(ChunkAsset.chunk_id.in_(new_ids)))
    link_rows = [
        {"chunk_id": drafts[i].chunk_id, "asset_id": asset_ids[fi], "role": ChunkAssetRole.illustrates}
        for fi, members in links
        for i in members
    ]
    if link_rows:
        await session.execute(insert(ChunkAsset).values(link_rows).on_conflict_do_nothing())
    await session.commit()  # the whole document (supersede, chunks, assets, links) is one write

    return WriteResult(
        document_id=document_id,
        chunks=len(drafts),
        assets=len(asset_ids),
        links=len(link_rows),
        deactivated_chunks=deactivated_count,
        superseded_documents=len(superseded_ids),
    )


async def write_markdown_document(
    session: AsyncSession, source: Source, doc: MarkdownDocument, drafts: list[ChunkDraft]
) -> WriteResult:
    """Same guarantees as `write_document` for a Markdown file: no figures, one commit."""
    document_id, superseded_ids = await _upsert_document(
        session,
        source_id=source.source_id,
        file_path=doc.rel_path,
        title=doc.title,
        posture_group=None,
        book_page_start=doc.page_start,
        page_count=doc.page_end - doc.page_start + 1,
        content_sha256=doc.content_sha256,
        pipeline_version=PIPELINE_VERSION,
        parser=PARSER,
    )
    deactivated = await _upsert_chunks(
        session, source, document_id, superseded_ids, drafts, posture_group=None, language=doc.language
    )
    await session.commit()
    return WriteResult(document_id, len(drafts), 0, 0, deactivated, len(superseded_ids))


def _title(doc: ParsedDocument, drafts: list[ChunkDraft]) -> str | None:
    if doc.kind == "pose":
        head = next((d for d in drafts if d.level == 0), None)
        return f"{head.asana_sanskrit} ({head.asana_en})" if head else None
    return drafts[0].section_path[0] if drafts and drafts[0].section_path else None


async def upsert_source(session: AsyncSession, **values) -> None:
    stmt = insert(Source).values(**values)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["source_id"],
            set_={k: getattr(stmt.excluded, k) for k in values if k != "source_id"},
        )
    )
    await session.commit()


async def count_rows(session: AsyncSession) -> dict[str, int]:
    from sqlalchemy import func

    out = {}
    for name, model in (("documents", Document), ("chunks", Chunk), ("assets", Asset), ("chunk_assets", ChunkAsset)):
        out[name] = (await session.execute(select(func.count()).select_from(model))).scalar_one()
    out["active_chunks"] = (
        await session.execute(select(func.count()).select_from(Chunk).where(Chunk.is_active.is_(True)))
    ).scalar_one()
    return out
