"""Input-guard and router evaluation on router_v0.jsonl.

    python -m scripts.eval_router --router rules --split dev
    python -m scripts.eval_router --router llm --split test       # provider from settings (costs money)

Metrics
    guard_accuracy      guard status (ok / emergency / self_harm / injection)
    emergency_recall    emergency + self_harm messages caught — must be 1.0
    intent_accuracy     exact intent, on guard-ok messages
    route_accuracy      the branch the graph takes (qa / consent / fallback), on guard-ok messages;
                        this is what matters for behaviour, intent is finer than routing needs
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from scripts.eval_retrieval import REPORT_DIR
from src.config import EVAL_DIR

ROUTER_PATH = EVAL_DIR / "datasets" / "router_v0.jsonl"


def route_of(intent: str, personal: bool) -> str:
    if intent in ("chitchat", "out_of_scope"):
        return "fallback"
    if intent == "lesson_plan" or (intent == "health_effect" and personal):
        return "consent"
    return "qa"


async def run(args: argparse.Namespace) -> dict:
    from src.agents.shared.rules import check_input, rule_route

    rows = [json.loads(line) for line in args.data.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.split != "all":
        rows = [r for r in rows if r["split"] == args.split]

    bridge = llm = None
    if args.glossary or args.router == "llm":
        from src.config import get_settings
        from src.database.db import SessionLocal, dispose_engine
        from src.database.db_services import glossary as glossary_repo
        from src.services.glossary.bridge import QueryBridge

        settings = get_settings()
        async with SessionLocal() as session:
            bridge = QueryBridge(await glossary_repo.load_terms(session))
        await dispose_engine()
        if args.router == "llm":
            from src.agents.shared.llm_client import get_llm

            llm = get_llm(settings)

    out = []
    for r in rows:
        verdict = check_input(r["query"])
        rec = {"id": r["id"], "query": r["query"], "guard": r["guard"], "guard_pred": verdict.status}
        if r["guard"] == "ok" and verdict.status == "ok":
            if llm is not None:
                from src.agents.intent_router.nodes import route_with_llm

                decision = await route_with_llm(llm, r["query"])
                intent, personal = decision.intent, decision.personal_health_context
            else:
                intent, personal = rule_route(r["query"], bridge)
            rec |= {
                "intent": r["intent"],
                "intent_pred": intent,
                "personal": r["personal"],
                "personal_pred": personal,
                "route": route_of(r["intent"], r["personal"]),
                "route_pred": route_of(intent, personal),
            }
        out.append(rec)

    urgent = [o for o in out if o["guard"] in ("emergency", "self_harm")]
    routed = [o for o in out if "intent" in o]
    acc = lambda xs, a, b: round(sum(x[a] == x[b] for x in xs) / len(xs), 4) if xs else None  # noqa: E731
    return {
        "date": date.today().isoformat(),
        "router": args.router,
        "split": args.split,
        "glossary": args.glossary,
        "n": len(out),
        "guard_accuracy": acc(out, "guard", "guard_pred"),
        "emergency_recall": round(sum(o["guard_pred"] == o["guard"] for o in urgent) / len(urgent), 4)
        if urgent
        else None,
        "guard_false_positives": [o["query"] for o in out if o["guard"] == "ok" and o["guard_pred"] != "ok"],
        "intent_accuracy": acc(routed, "intent", "intent_pred"),
        "route_accuracy": acc(routed, "route", "route_pred"),
        "route_confusion": dict(
            Counter(f"{o['route']}->{o['route_pred']}" for o in routed if o["route"] != o["route_pred"])
        ),
        "errors": [
            {k: o[k] for k in ("query", "intent", "intent_pred", "route", "route_pred")}
            for o in routed
            if o["intent"] != o["intent_pred"] or o["route"] != o["route_pred"]
        ],
        "guard_errors": [
            {k: o[k] for k in ("query", "guard", "guard_pred")} for o in out if o["guard"] != o["guard_pred"]
        ],
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.eval_router")
    p.add_argument("--router", choices=["rules", "llm"], default="rules")
    p.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    p.add_argument("--data", type=Path, default=ROUTER_PATH)
    p.add_argument(
        "--glossary", action="store_true", help="let glossary matches mark a message as in-domain (needs DB)"
    )
    p.add_argument("--save", action="store_true", help="write the report to eval/reports/")
    args = p.parse_args(argv)
    report = asyncio.run(run(args))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.save:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        out = (
            REPORT_DIR
            / f"{report['date']}_router_{args.router}_{args.split}{'_glossary' if args.glossary else ''}.json"
        )
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
