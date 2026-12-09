"""Queries on `chunks`: filtered listing, lookups, and lexical (full-text) search."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import String, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from src.database.models import Asset, Chunk, ChunkAsset, ChunkEmbedding, Collection, PostureGroup, Source

# ts_headline options: short fragments around the matches, matches wrapped in **…**
HEADLINE_OPTIONS = "StartSel=**, StopSel=**, MaxWords=35, MinWords=12, MaxFragments=2"


@dataclass(slots=True, frozen=True)
class ChunkFilters:
    posture_group: PostureGroup | None = None
    asana: str | None = None  # Sanskrit name, case-insensitive
    section: str | None = None  # case-insensitive
    safety_critical: bool | None = None
    level: int | None = None
    document_id: uuid.UUID | None = None
    collection: Collection | None = None
    domain: str | None = None  # source domain = the coach's knowledge area
    include_inactive: bool = False

    def clauses(self) -> list[ColumnElement[bool]]:
        out: list[ColumnElement[bool]] = []
        if not self.include_inactive:
            out.append(Chunk.is_active.is_(True))
        if self.posture_group is not None:
            out.append(Chunk.posture_group == self.posture_group)
        if self.asana:
            out.append(func.lower(Chunk.asana_sanskrit) == self.asana.lower())
        if self.section:
            out.append(func.lower(Chunk.section) == self.section.lower())
        if self.safety_critical is not None:
            out.append(Chunk.safety_critical.is_(self.safety_critical))
        if self.level is not None:
            out.append(Chunk.chunk_level == self.level)
        if self.document_id is not None:
            out.append(Chunk.document_id == self.document_id)
        if self.collection is not None:
            out.append(Chunk.collection == self.collection)
        if self.domain is not None:
            out.append(Chunk.source_id.in_(select(Source.source_id).where(Source.domain == self.domain)))
        return out


async def list_chunks(
    session: AsyncSession, filters: ChunkFilters, *, limit: int, offset: int
) -> tuple[list[Chunk], int]:
    where = filters.clauses()
    rows = await session.scalars(
        select(Chunk)
        .where(*where)
        # reading order: by book page, then the order inside the document
        .order_by(Chunk.page_start.nulls_last(), Chunk.document_id, Chunk.ordinal)
        .limit(limit)
        .offset(offset)
    )
    total = await session.scalar(select(func.count()).select_from(Chunk).where(*where))
    return list(rows), total or 0


async def get_chunk(session: AsyncSession, chunk_id: uuid.UUID) -> Chunk | None:
    return await session.get(Chunk, chunk_id)


async def get_chunks(session: AsyncSession, chunk_ids: list[uuid.UUID]) -> dict[uuid.UUID, Chunk]:
    if not chunk_ids:
        return {}
    rows = await session.scalars(select(Chunk).where(Chunk.chunk_id.in_(chunk_ids)))
    return {c.chunk_id: c for c in rows}


async def assets_for_chunks(session: AsyncSession, chunk_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[Asset]]:
    """Linked figures per chunk, in page order."""
    if not chunk_ids:
        return {}
    rows = await session.execute(
        select(ChunkAsset.chunk_id, Asset)
        .join(Asset, Asset.asset_id == ChunkAsset.asset_id)
        .where(ChunkAsset.chunk_id.in_(chunk_ids))
        .order_by(Asset.page, Asset.asset_id)
    )
    out: dict[uuid.UUID, list[Asset]] = {cid: [] for cid in chunk_ids}
    for chunk_id, asset in rows.all():
        out[chunk_id].append(asset)
    return out


@dataclass(slots=True, frozen=True)
class ChunkHit:
    """A ranked search result. `score` is mode-specific: ts_rank_cd for lexical,
    cosine similarity (1 = identical direction) for semantic."""

    chunk: Chunk
    score: float
    headline: str


async def fts_search(
    session: AsyncSession,
    query: str,
    filters: ChunkFilters,
    *,
    top_k: int,
    match: Literal["all", "any"] = "all",
) -> list[ChunkHit]:
    """Postgres full-text search over `chunks.fts` (generated column, GIN index).

    match="all" (default, what the API uses): websearch_to_tsquery understands
    user-style syntax (quoted phrases, `or`, `-word`) and requires every term.
    match="any": any term matches; used to measure how much AND semantics cost
    on natural-language questions (Phase 4).
    ts_rank_cd ranks by cover density: matches that sit close together score
    higher than the same words scattered across the chunk.
    """
    if match == "all":
        tsq = func.websearch_to_tsquery("english", query)
    else:
        # OR semantics for natural-language questions: any one stemmed term is enough,
        # and ts_rank_cd still puts chunks that match more (and closer) terms first.
        # plainto_tsquery renders as 'a' & 'b' & 'c'; the lexemes are quoted, so
        # replacing the operator text is safe.
        tsq = func.cast(  # type: ignore[assignment]  # both branches are tsquery expressions
            func.regexp_replace(func.cast(func.plainto_tsquery("english", query), String), " & ", " | ", "g"),
            TSQUERY,
        )
    rank = func.ts_rank_cd(Chunk.fts, tsq).label("score")
    headline = func.ts_headline("english", Chunk.content, tsq, HEADLINE_OPTIONS).label("headline")
    rows = await session.execute(
        select(Chunk, rank, headline)
        .where(Chunk.fts.op("@@")(tsq), *filters.clauses())
        .order_by(rank.desc(), Chunk.chunk_id)  # chunk_id: stable order for equal scores
        .limit(top_k)
    )
    return [ChunkHit(chunk=c, score=float(s), headline=h) for c, s, h in rows.all()]


SNIPPET_CHARS = 240


async def vector_search(
    session: AsyncSession,
    query_vector: list[float],
    model_tag: str,
    filters: ChunkFilters,
    *,
    top_k: int,
) -> list[ChunkHit]:
    """Nearest chunks by cosine distance (pgvector `<=>`).

    Vectors are L2-normalized, so cosine similarity = 1 - distance. Filters are
    applied in the same query; with ~600 chunks Postgres may prefer an exact scan
    over the HNSW index, which is fine (and exact). On a large corpus with
    selective filters, pgvector >= 0.8's `hnsw.iterative_scan` avoids returning
    fewer than top_k rows after filtering.
    """
    distance = ChunkEmbedding.embedding.cosine_distance(query_vector).label("distance")
    rows = await session.execute(
        select(Chunk, distance)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == Chunk.chunk_id)
        .where(ChunkEmbedding.model == model_tag, *filters.clauses())
        .order_by(distance, Chunk.chunk_id)
        .limit(top_k)
    )
    return [ChunkHit(chunk=c, score=1.0 - float(d), headline=_snippet(c.content)) for c, d in rows.all()]


def _snippet(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= SNIPPET_CHARS else text[:SNIPPET_CHARS].rsplit(" ", 1)[0] + " …"


async def active_section_paths(session: AsyncSession) -> list[tuple[uuid.UUID, list[str]]]:
    """(chunk_id, section_path) of every active chunk — the eval's gold-label index."""
    rows = await session.execute(select(Chunk.chunk_id, Chunk.section_path).where(Chunk.is_active.is_(True)))
    return [(cid, list(path)) for cid, path in rows.all()]
