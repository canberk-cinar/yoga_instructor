"""Retrieval evaluation against the gold set.

    python -m src.eval.retrieval_eval --mode lexical
    python -m src.eval.retrieval_eval --mode lexical_any --filters '{"posture_group": "standing"}'

Gold items name their relevant chunks by `section_path` (not by chunk_id), e.g.
["Vrksasana", "Working"]. Paths are resolved to chunk ids at run time, so the
labels survive re-ingestion even when ids change; paths that no longer match
anything are reported as unresolved instead of being silently ignored.
A trailing "part N" is ignored when matching (long sections are split into parts).

Modes:
    lexical      Postgres full-text, all terms must match (what POST /search does)
    lexical_any  same index, any term may match, ranked by ts_rank_cd
    semantic     cosine similarity over chunk embeddings (needs a backfill first)
    hybrid       RRF of lexical_any + semantic (--rrf-k, --weights)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import BACKEND_DIR, get_settings
from src.database.models import Chunk, PostureGroup
from src.embeddings.base import EmbeddingProvider
from src.eval.metrics import QueryResult, aggregate, query_metrics
from src.repositories.chunk_repo import ChunkFilters
from src.services.fusion import RRF_K
from src.services.retrieval import prepare_query, retrieve

GOLD_PATH = BACKEND_DIR / "eval" / "datasets" / "gold_v0.jsonl"
REPORT_DIR = BACKEND_DIR / "eval" / "reports"
MODES = ("lexical", "lexical_any", "semantic", "hybrid")
TOP_K = 10
_PART = re.compile(r"^part \d+$")


@dataclass(slots=True, frozen=True)
class GoldItem:
    id: str
    lang: str
    type: str
    query: str
    shared_terms: bool
    relevant: list[tuple[tuple[str, ...], int]]  # (section path, grade)


def load_gold(path: Path = GOLD_PATH) -> list[GoldItem]:
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        items.append(
            GoldItem(
                id=d["id"],
                lang=d["lang"],
                type=d["type"],
                query=d["query"],
                shared_terms=bool(d.get("shared_terms", False)),
                relevant=[(tuple(r["path"]), int(r["grade"])) for r in d["relevant"]],
            )
        )
    return items


def normalize_path(section_path: list[str]) -> tuple[str, ...]:
    """Drop a trailing "part N" so split sections count as one place in the book."""
    path = list(section_path)
    if path and _PART.match(path[-1]):
        path.pop()
    return tuple(path)


async def path_index(session: AsyncSession) -> dict[tuple[str, ...], list[uuid.UUID]]:
    """Every active chunk, keyed by its normalized section path."""
    rows = await session.execute(
        select(Chunk.chunk_id, Chunk.section_path).where(Chunk.is_active.is_(True))
    )
    index: dict[tuple[str, ...], list[uuid.UUID]] = defaultdict(list)
    for chunk_id, section_path in rows.all():
        index[normalize_path(section_path)].append(chunk_id)
    return index


def resolve_grades(
    item: GoldItem, index: dict[tuple[str, ...], list[uuid.UUID]]
) -> tuple[dict[uuid.UUID, int], list[tuple[str, ...]]]:
    """Graded relevance for one item, plus the paths that matched nothing."""
    grades: dict[uuid.UUID, int] = {}
    unresolved = []
    for path, grade in item.relevant:
        ids = index.get(path)
        if not ids:
            unresolved.append(path)
            continue
        for chunk_id in ids:
            grades[chunk_id] = max(grades.get(chunk_id, 0), grade)
    return grades, unresolved


async def rank(
    session: AsyncSession,
    mode: str,
    query: str,
    filters: ChunkFilters,
    top_k: int = TOP_K,
    embedder: EmbeddingProvider | None = None,
    **retrieval_options,
) -> list[uuid.UUID]:
    if mode not in MODES:
        raise ValueError(f"Unknown mode {mode!r}; choose from {MODES}")
    if mode in ("semantic", "hybrid") and embedder is None:
        raise ValueError(f"{mode} mode needs an embedding provider")
    bridge = retrieval_options.pop("bridge", None)
    query, _ = prepare_query(query, mode, bridge)
    hits = await retrieve(
        session, mode, query, filters, top_k=top_k, embedder=embedder, **retrieval_options
    )
    return [h.chunk.chunk_id for h in hits]


def parse_filters(raw: str | None) -> ChunkFilters:
    if not raw:
        return ChunkFilters()
    d = json.loads(raw)
    if d.get("posture_group"):
        d["posture_group"] = PostureGroup(d["posture_group"])
    return ChunkFilters(**d)


async def evaluate(
    session: AsyncSession,
    items: list[GoldItem],
    mode: str,
    filters: ChunkFilters,
    embedder: EmbeddingProvider | None = None,
    **retrieval_options,
) -> dict:
    index = await path_index(session)
    results: list[QueryResult] = []
    latencies: list[float] = []
    unresolved: dict[str, list[list[str]]] = {}
    misses: list[dict] = []
    for item in items:
        grades, missing = resolve_grades(item, index)
        if missing:
            unresolved[item.id] = [list(p) for p in missing]
        t0 = time.perf_counter()
        ranked = await rank(session, mode, item.query, filters, embedder=embedder, **dict(retrieval_options))
        latencies.append((time.perf_counter() - t0) * 1000)
        m = query_metrics(ranked, grades)
        results.append(
            QueryResult(
                qid=item.id,
                metrics=m,
                tags={
                    "lang": item.lang,
                    "type": item.type,
                    "lang+terms": f"{item.lang}/{'shared' if item.shared_terms else 'no-shared'}",
                },
            )
        )
        if m["hit@10"] == 0:
            misses.append({"id": item.id, "lang": item.lang, "type": item.type, "query": item.query})
    return {
        "mode": mode,
        "date": date.today().isoformat(),
        "gold": None,  # set by the CLI
        "queries": len(items),
        "overall": aggregate(results)["all"],
        "by_lang": aggregate(results, "lang"),
        "by_lang_terms": aggregate(results, "lang+terms"),
        "by_type": aggregate(results, "type"),
        "unresolved_paths": unresolved,
        "no_hit_at_10": misses,
        "per_query": {r.qid: r.metrics for r in results},
        "latency_ms": _percentiles(latencies),
    }


def _percentiles(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    v = sorted(values)
    return {"p50": round(v[len(v) // 2], 1), "p95": round(v[int(len(v) * 0.95)], 1), "max": round(v[-1], 1)}


def _table(title: str, groups: dict[str, dict[str, float]]) -> str:
    cols = ["n", "hit@5", "hit@10", "recall@10", "mrr@10", "ndcg@10"]
    lines = [f"\n{title}", f"{'':<18}" + "".join(f"{c:>11}" for c in cols)]
    for name, g in groups.items():
        lines.append(f"{name:<18}" + "".join(f"{g[c]:>11.3f}" if c != "n" else f"{int(g[c]):>11}" for c in cols))
    return "\n".join(lines)


async def _main(args: argparse.Namespace) -> int:
    from src.database.session import build_engine, build_sessionmaker

    items = load_gold(args.gold)
    settings = get_settings()
    embedder = None
    if args.mode in ("semantic", "hybrid"):
        from src.embeddings.registry import get_provider

        embedder = get_provider(settings)
    options = {"rrf_k": args.rrf_k, "weights": tuple(args.weights)} if args.mode == "hybrid" else {}
    if args.glossary != "off":
        from src.glossary.bridge import QueryBridge
        from src.repositories import glossary_repo

        engine0 = build_engine(settings)
        async with build_sessionmaker(engine0)() as session:
            terms = await glossary_repo.load_terms(session)
        await engine0.dispose()
        categories = {"asanas": {"asana"}, "all": {"asana", "concept"}}[args.glossary]
        options["bridge"] = QueryBridge(terms, categories=frozenset(categories))
    if args.rerank:
        from src.embeddings.reranker import CrossEncoderReranker

        options["reranker"] = CrossEncoderReranker(args.rerank)
        options["rerank_candidates"] = args.rerank_candidates
    engine = build_engine(settings)
    try:
        async with build_sessionmaker(engine)() as session:
            report = await evaluate(
                session, items, args.mode, parse_filters(args.filters), embedder, **options
            )
    finally:
        await engine.dispose()

    report["filters"] = json.loads(args.filters) if args.filters else {}  # as typed, for the record
    report["gold"] = args.gold.name
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    label = f"{args.mode}-{embedder.model_tag}" if embedder else args.mode
    if args.gold.resolve() != GOLD_PATH.resolve():  # keep reports of different sets apart
        label = f"{args.gold.stem}_{label}"
    if args.mode == "hybrid":
        label += f"-k{args.rrf_k}-w{args.weights[0]:g}_{args.weights[1]:g}"
        report["rrf"] = {"k": args.rrf_k, "weights": {"lexical": args.weights[0], "semantic": args.weights[1]}}
    if args.glossary != "off":
        label += f"+gloss-{args.glossary}"
    report["glossary"] = args.glossary
    if args.rerank:
        label += f"+rerank-{args.rerank.split('/')[-1]}-c{args.rerank_candidates}"
        report["rerank"] = {"model": args.rerank, "candidates": args.rerank_candidates}
    report["model"] = embedder.model_tag if embedder else None
    out = REPORT_DIR / f"{report['date']}_{label}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"mode={args.mode}  queries={report['queries']}  report={out}")
    print(_table("Overall", {"all": report["overall"]}))
    print(_table("By language", report["by_lang"]))
    print(_table("By language and shared terms", report["by_lang_terms"]))
    print(_table("By question type", report["by_type"]))
    if report["unresolved_paths"]:
        print("\nUNRESOLVED gold paths (fix the gold set):", json.dumps(report["unresolved_paths"], ensure_ascii=False))
        return 2
    print(f"\nQueries with no relevant chunk in the top {TOP_K}: {len(report['no_hit_at_10'])}")
    print(f"Retrieval latency per query (ms): {report['latency_ms']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m src.eval.retrieval_eval")
    p.add_argument("--mode", choices=MODES, default="lexical")
    p.add_argument("--gold", type=Path, default=GOLD_PATH)
    p.add_argument("--filters", help='JSON, e.g. \'{"posture_group": "standing"}\'')
    p.add_argument("--rrf-k", type=int, default=RRF_K, help="hybrid: RRF k (default 60)")
    p.add_argument(
        "--weights", type=float, nargs=2, default=(1.0, 1.0), metavar=("LEXICAL", "SEMANTIC"),
        help="hybrid: RRF weight per leg",
    )
    p.add_argument("--rerank", help="cross-encoder model name, e.g. BAAI/bge-reranker-base")
    p.add_argument(
        "--glossary", choices=["off", "asanas", "all"], default="off",
        help="query bridge: off, pose names only, or pose names + concept vocabulary",
    )
    p.add_argument("--rerank-candidates", type=int, default=20)
    return asyncio.run(_main(p.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
