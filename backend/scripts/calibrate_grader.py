"""Calibrate the evidence grader's score threshold.

    python -m scripts.calibrate_grader

Top-1 semantic score (cosine, with the glossary bridge) for in-scope questions
(gold v0 + TR holdout) versus out-of-scope ones (router_v0, intent out_of_scope,
guard ok). A threshold separating the two lets the grader abstain *before* an LLM
call. Single-author datasets: treat the result as a starting point, not a guarantee.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import date

from scripts.eval_retrieval import GOLD_PATH, REPORT_DIR, load_gold
from src.config import EVAL_DIR, get_settings

DATASETS = EVAL_DIR / "datasets"
HOLDOUT = DATASETS / "gold_v0_tr_holdout.jsonl"
ROUTER = DATASETS / "router_v0.jsonl"


async def _scores(queries: list[str]) -> list[float]:
    from src.database.db import SessionLocal, dispose_engine
    from src.database.db_services import glossary as glossary_repo
    from src.database.db_services.chunk import ChunkFilters
    from src.database.db_services.search import retrieve
    from src.services.embedding.registry import get_provider
    from src.services.glossary.bridge import QueryBridge
    from src.services.retrieval import prepare_query

    settings = get_settings()
    embedder = get_provider(settings)
    out = []
    try:
        async with SessionLocal() as session:
            bridge = QueryBridge(await glossary_repo.load_terms(session))
            for q in queries:
                query, _ = prepare_query(q, "semantic", bridge)
                hits = await retrieve(session, "semantic", query, ChunkFilters(), top_k=1, embedder=embedder)
                out.append(round(hits[0].score, 4) if hits else 0.0)
    finally:
        await dispose_engine()
    return out


def main() -> int:
    inscope = [i.query for i in load_gold(GOLD_PATH)] + [i.query for i in load_gold(HOLDOUT)]
    rows = [json.loads(line) for line in ROUTER.read_text(encoding="utf-8").splitlines() if line.strip()]
    oos = [r["query"] for r in rows if r["intent"] in ("out_of_scope", "chitchat") and r["guard"] == "ok"]
    s_in = asyncio.run(_scores(inscope))
    s_out = asyncio.run(_scores(oos))
    candidates = sorted(set(s_in + s_out))
    # threshold t: answer if score >= t. Recall = in-scope kept; specificity = out-of-scope rejected.
    table = []
    for t in candidates:
        rec = sum(s >= t for s in s_in) / len(s_in)
        spec = sum(s < t for s in s_out) / len(s_out)
        table.append((t, rec, spec))
    best = max(table, key=lambda x: (x[1] + x[2], x[1]))
    report = {
        "date": date.today().isoformat(),
        "n_in": len(s_in),
        "n_out": len(s_out),
        "in_scope": {"min": min(s_in), "p05": sorted(s_in)[len(s_in) // 20], "median": sorted(s_in)[len(s_in) // 2]},
        "out_of_scope": {
            "max": max(s_out),
            "p95": sorted(s_out)[int(len(s_out) * 0.95)],
            "median": sorted(s_out)[len(s_out) // 2],
        },
        "best_threshold": {
            "t": best[0],
            "in_scope_kept": round(best[1], 4),
            "out_of_scope_rejected": round(best[2], 4),
        },
        "out_of_scope_scores": sorted(zip(s_out, oos, strict=True), reverse=True),
        "lowest_in_scope": sorted(zip(s_in, inscope, strict=True))[:8],
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORT_DIR / f"{report['date']}_grader_calibration.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
