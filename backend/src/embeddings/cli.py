"""Embedding command line.

    python -m src.embeddings.cli prepare-model       # once: bf16 safetensors copy under storage/models/
    python -m src.embeddings.cli backfill            # embed active chunks that have no vector yet
    python -m src.embeddings.cli backfill --limit 16 # try a few first
    python -m src.embeddings.cli stats

Resumable: every batch is committed on its own, and only chunks without a
vector for the configured model tag are selected, so an interrupted run simply
continues where it stopped. Re-running after a successful run writes nothing.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import resource
import sys
import time

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.config import get_settings
from src.database.models import Chunk, ChunkEmbedding
from src.embeddings.base import EmbeddingProvider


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
    sessionmaker: async_sessionmaker[AsyncSession],
    provider: EmbeddingProvider,
    *,
    batch_size: int,
    limit: int | None = None,
    progress: bool = True,
) -> dict:
    async with sessionmaker() as session:
        todo = await missing_chunks(session, provider.model_tag, limit)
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
        async with sessionmaker() as session, session.begin():
            await session.execute(insert(ChunkEmbedding).values(rows).on_conflict_do_nothing())
        written += len(rows)
        if progress:
            rate = written / (time.perf_counter() - started)
            print(f"\r{written}/{len(todo)} chunks  ({rate:.1f}/s)", end="", file=sys.stderr, flush=True)
    if progress and todo:
        print(file=sys.stderr)
    return {
        "model": provider.model_tag,
        "embedded": written,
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


def _peak_rss_mb() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


async def _run(args: argparse.Namespace) -> int:
    from src.database.session import build_engine, build_sessionmaker

    settings = get_settings()
    engine = build_engine(settings)
    sessionmaker = build_sessionmaker(engine)
    try:
        if args.command == "prepare-model":
            from src.embeddings.bge_m3 import save_local_copy
            from src.embeddings.registry import local_model_path

            path = save_local_copy(
                settings.embedding_model, settings.embedding_dtype, local_model_path(settings)
            )
            print(f"saved {settings.embedding_model} ({settings.embedding_dtype}) to {path}")
            return 0
        if args.command == "stats":
            async with sessionmaker() as session:
                print(json.dumps(await coverage(session, settings.embedding_model_tag), indent=2))
            return 0

        from src.embeddings.registry import get_provider

        if args.dtype:
            # Compute dtype only: the stored weights and the model tag stay the same.
            # Measured on the dev CPU (AVX2, no native bf16): fp32 encodes long chunks
            # ~5.7x faster than bf16, and fp32/bf16 vectors agree to cosine >= 0.9999.
            settings = settings.model_copy(update={"embedding_dtype": args.dtype})
        t0 = time.perf_counter()
        provider = get_provider(settings)
        load_s = round(time.perf_counter() - t0, 1)
        result = await backfill(
            sessionmaker, provider, batch_size=args.batch_size or settings.embedding_batch_size,
            limit=args.limit,
        )
        async with sessionmaker() as session:
            result |= await coverage(session, provider.model_tag)
        result |= {
            "compute_dtype": settings.embedding_dtype,
            "model_load_seconds": load_s,
            "peak_rss_mb": _peak_rss_mb(),
        }
        print(json.dumps(result, indent=2))
        return 0
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m src.embeddings.cli")
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("backfill", help="Embed active chunks that have no vector yet")
    b.add_argument("--batch-size", type=int)
    b.add_argument("--limit", type=int, help="embed at most N chunks (for a trial run)")
    b.add_argument(
        "--dtype", choices=["float32", "bfloat16"],
        help="compute dtype for this run (default: settings). float32 is much faster on CPUs without bf16",
    )
    sub.add_parser("stats", help="How many active chunks have a vector")
    sub.add_parser("prepare-model", help="Store a local copy of the model in the configured dtype")
    return asyncio.run(_run(p.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
