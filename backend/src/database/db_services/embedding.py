"""Chunk embeddings: what is missing, the resumable backfill job, coverage.

`backfill` is a background-job body: it owns its sessions (one per batch) and calls the
embedding service; it is run by scripts/embeddings.py and by tests.
"""

from __future__ import annotations

import asyncio
import sys
import time

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db import SessionLocal
from src.database.models import Chunk, ChunkEmbedding
from src.services.embedding.base import EmbeddingProvider


async def missing_chunks(session: AsyncSession, model_tag: str, limit: int | None) -> list[tuple]:
    """Active chunks without a vector for `model_tag`, in a stable order."""
    stmt = (
        select(Chunk.chunk_id, Chunk.content_for_embedding)
        .outerjoin(
            ChunkEmbedding,
            and_(ChunkEmbedding.chunk_id == Chunk.chunk_id, ChunkEmbedding.model == model_tag),
        )
        .where(Chunk.is_active.is_(True), ChunkEmbedding.chunk_id.is_(None))
        .order_by(Chunk.chunk_id)
    )
    if limit:
        stmt = stmt.limit(limit)
    return list((await session.execute(stmt)).all())


async def backfill(
    provider: EmbeddingProvider,
    *,
    batch_size: int,
    limit: int | None = None,
    progress: bool = True,
) -> dict:
    async with SessionLocal() as session:
        todo = await missing_chunks(session, provider.model_tag, limit)
    # A chunk the model would truncate gets no vector and is reported; the rest are embedded.
    oversize = await asyncio.to_thread(provider.oversize, [text for _, text in todo])
    too_long = [{"chunk_id": str(todo[i][0]), "tokens": n} for i, n in oversize.items()]
    todo = [row for i, row in enumerate(todo) if i not in oversize]
    # Similar lengths in one batch: a batch is padded to its longest text, so mixing
    # a 20-token and a 700-token chunk makes the short one cost 700 tokens of compute.
    todo.sort(key=lambda row: len(row[1]))
    started = time.perf_counter()
    written = 0
    for i in range(0, len(todo), batch_size):
        batch = todo[i : i + batch_size]
        # CPU-bound encoding runs in a thread so this loop stays a normal coroutine.
        vectors = await asyncio.to_thread(provider.embed_documents, [text for _, text in batch])
        rows = [
            {"chunk_id": cid, "model": provider.model_tag, "embedding": vec}
            for (cid, _), vec in zip(batch, vectors, strict=True)
        ]
        async with SessionLocal() as session:  # one batch = one commit: an interrupted run resumes
            await session.execute(insert(ChunkEmbedding).values(rows).on_conflict_do_nothing())
            await session.commit()
        written += len(rows)
        if progress:
            rate = written / (time.perf_counter() - started)
            print(f"\r{written}/{len(todo)} chunks  ({rate:.1f}/s)", end="", file=sys.stderr, flush=True)
    if progress and todo:
        print(file=sys.stderr)
    return {
        "model": provider.model_tag,
        "embedded": written,
        "too_long": too_long,
        "seconds": round(time.perf_counter() - started, 1),
        "chunks_per_second": round(written / max(time.perf_counter() - started, 1e-9), 2),
    }


async def coverage(session: AsyncSession, model_tag: str) -> dict:
    active = await session.scalar(select(func.count()).select_from(Chunk).where(Chunk.is_active.is_(True)))
    embedded = await session.scalar(
        select(func.count())
        .select_from(ChunkEmbedding)
        .join(Chunk, Chunk.chunk_id == ChunkEmbedding.chunk_id)
        .where(ChunkEmbedding.model == model_tag, Chunk.is_active.is_(True))
    )
    return {"model": model_tag, "active_chunks": active, "embedded_active_chunks": embedded}
