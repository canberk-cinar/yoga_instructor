"""Embedding command line.

    python -m scripts.embeddings prepare-model       # once: bf16 safetensors copy under storage/models/
    python -m scripts.embeddings backfill            # embed active chunks that have no vector yet
    python -m scripts.embeddings backfill --limit 16 # try a few first
    python -m scripts.embeddings stats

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

from src.config import get_settings
from src.database.db import SessionLocal, dispose_engine
from src.database.db_services.embedding import backfill, coverage


def _peak_rss_mb() -> float:
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    try:
        if args.command == "prepare-model":
            from src.services.embedding.bge_m3 import save_local_copy
            from src.services.embedding.registry import local_model_path

            path = save_local_copy(settings.embedding_model, settings.embedding_dtype, local_model_path(settings))
            print(f"saved {settings.embedding_model} ({settings.embedding_dtype}) to {path}")
            return 0
        if args.command == "stats":
            async with SessionLocal() as session:
                print(json.dumps(await coverage(session, settings.embedding_model_tag), indent=2))
            return 0

        from src.services.embedding.registry import get_provider

        if args.dtype:
            # Compute dtype only: the stored weights and the model tag stay the same.
            # Measured on the dev CPU (AVX2, no native bf16): fp32 encodes long chunks
            # ~5.7x faster than bf16, and fp32/bf16 vectors agree to cosine >= 0.9999.
            settings = settings.model_copy(update={"embedding_dtype": args.dtype})
        t0 = time.perf_counter()
        provider = get_provider(settings)
        load_s = round(time.perf_counter() - t0, 1)
        result = await backfill(
            provider,
            batch_size=args.batch_size or settings.embedding_batch_size,
            limit=args.limit,
        )
        async with SessionLocal() as session:
            result |= await coverage(session, provider.model_tag)
        result |= {
            "compute_dtype": settings.embedding_dtype,
            "model_load_seconds": load_s,
            "peak_rss_mb": _peak_rss_mb(),
        }
        print(json.dumps(result, indent=2))
        if result["too_long"]:
            print("Some chunks exceed the model's token limit and have no vector; split them.", file=sys.stderr)
            return 1
        return 0
    finally:
        await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.embeddings")
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("backfill", help="Embed active chunks that have no vector yet")
    b.add_argument("--batch-size", type=int)
    b.add_argument("--limit", type=int, help="embed at most N chunks (for a trial run)")
    b.add_argument(
        "--dtype",
        choices=["float32", "bfloat16"],
        help="compute dtype for this run (default: settings). float32 is much faster on CPUs without bf16",
    )
    sub.add_parser("stats", help="How many active chunks have a vector")
    sub.add_parser("prepare-model", help="Store a local copy of the model in the configured dtype")
    return asyncio.run(_run(p.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
