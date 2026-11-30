"""Answer-level evaluation on a gold set.

    python -m src.eval.answer_eval                      # provider from settings
    python -m src.eval.answer_eval --provider fake      # plumbing only, no API key
    python -m src.eval.answer_eval --limit 10           # cap the number of (paid) calls

Per question:
    context_has_gold   a gold-relevant chunk was among the sources given to the model (retrieval)
    answered           answerable and at least one verified claim
    gold_cited         a cited chunk is gold-relevant (grade >= 1)
    citation_validity  kept citations / produced citations (invented ids are dropped)
Faithfulness (is each claim true to its cited text?) needs a judge model and is not
computed here.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

from src.config import get_settings
from src.eval.retrieval_eval import GOLD_PATH, REPORT_DIR, load_gold, path_index, resolve_grades
from src.llm.base import Tier
from src.repositories.chunk_repo import ChunkFilters


def _mean(xs: list[float]) -> float:
    return round(sum(xs) / len(xs), 4) if xs else 0.0


async def run(args: argparse.Namespace) -> dict:
    from src.answers.service import answer_question
    from src.database.session import build_engine, build_sessionmaker
    from src.embeddings.registry import get_provider
    from src.glossary.bridge import QueryBridge
    from src.llm.registry import get_llm
    from src.repositories import glossary_repo

    settings = get_settings()
    if args.provider:
        settings = settings.model_copy(update={"llm_provider": args.provider})
    llm = get_llm(settings)
    embedder = get_provider(settings)
    items = load_gold(args.gold)[: args.limit or None]

    engine = build_engine(settings)
    rows = []
    try:
        async with build_sessionmaker(engine)() as session:
            index = await path_index(session)
            bridge = QueryBridge(await glossary_repo.load_terms(session))
            for item in items:
                grades, _ = resolve_grades(item, index)
                gold = {cid for cid, g in grades.items() if g > 0}
                t0 = time.perf_counter()
                v = await answer_question(
                    session, item.query, ChunkFilters(), llm=llm, embedder=embedder,
                    bridge=bridge, n_sources=args.n_sources,
                )
                kept = sum(len(c.chunk_ids) for c in v.claims)
                produced = kept + v.dropped_citations
                rows.append({
                    "id": item.id, "lang": item.lang, "type": item.type, "query": item.query,
                    "context_has_gold": any(s.chunk_id in gold for s in v.sources),
                    "answered": v.answerable and bool(v.claims),
                    "gold_cited": bool(gold & set(v.cited_chunk_ids)),
                    "citation_validity": kept / produced if produced else None,
                    "abstain_reason": v.abstain_reason,
                    "dropped_claims": v.dropped_claims,
                    "cites_safety_content": v.cites_safety_content,
                    "claims": [c.text for c in v.claims],
                    "model": v.model,
                    "tokens": {"in": v.usage.input_tokens, "out": v.usage.output_tokens,
                               "cache_read": v.usage.cache_read_input_tokens},
                    "ms": round((time.perf_counter() - t0) * 1000, 1),
                })
    finally:
        await engine.dispose()

    def agg(rs: list[dict]) -> dict:
        valid = [r["citation_validity"] for r in rs if r["citation_validity"] is not None]
        return {
            "n": len(rs),
            "context_has_gold": _mean([float(r["context_has_gold"]) for r in rs]),
            "answered": _mean([float(r["answered"]) for r in rs]),
            "gold_cited": _mean([float(r["gold_cited"]) for r in rs]),
            "citation_validity": _mean(valid),
        }

    ms = sorted(r["ms"] for r in rows)
    return {
        "date": date.today().isoformat(),
        "gold": args.gold.name,
        "provider": llm.name,
        "strong_model": llm.model_for(Tier.strong),
        "n_sources": args.n_sources,
        "overall": agg(rows),
        "by_lang": {lang: agg([r for r in rows if r["lang"] == lang]) for lang in sorted({r["lang"] for r in rows})},
        "abstain_reasons": dict(Counter(r["abstain_reason"] for r in rows if r["abstain_reason"])),
        "tokens": {k: sum(r["tokens"][k] for r in rows) for k in ("in", "out", "cache_read")},
        "latency_ms": {"p50": ms[len(ms) // 2], "p95": ms[int(len(ms) * 0.95)], "max": ms[-1]} if ms else {},
        "per_query": rows,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m src.eval.answer_eval")
    p.add_argument("--gold", type=Path, default=GOLD_PATH)
    p.add_argument("--provider", choices=["anthropic", "fake"])
    p.add_argument("--limit", type=int, help="evaluate only the first N questions (cost control)")
    p.add_argument("--n-sources", type=int, default=8)
    args = p.parse_args(argv)
    report = asyncio.run(run(args))
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"{report['date']}_answer_{report['provider']}"
    if args.gold.resolve() != GOLD_PATH.resolve():
        stem = f"{report['date']}_{args.gold.stem}_answer_{report['provider']}"
    out = REPORT_DIR / f"{stem}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_query"}, indent=2, ensure_ascii=False))
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
