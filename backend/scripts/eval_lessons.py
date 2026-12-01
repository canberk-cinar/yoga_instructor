"""Lesson-plan evaluation on persona_v0 through the agent graph (../../plan.md §9.5).

    python -m scripts.eval_lessons --provider fake        # the deterministic baseline, no key
    python -m scripts.eval_lessons --provider anthropic   # costs money (~1-3 strong calls per persona)

Healthy personas (request + "yok"): plan produced, P1/P3/P4/P5/P8 pass rate, source llm|baseline,
attempts. Condition personas: the plan must be closed (100 %) and no LLM call may follow
the health answer. P2, P6, P7, P9, P10 need rules, a judge or an expert.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import date

from scripts.eval_retrieval import REPORT_DIR
from src.config import EVAL_DIR

PERSONAS = EVAL_DIR / "datasets" / "personas_v0.jsonl"


async def run(args: argparse.Namespace) -> dict:
    from langgraph.checkpoint.memory import InMemorySaver

    from src.agents.graph import ChatAgent
    from src.agents.shared.llm_client import get_llm
    from src.agents.shared.runtime import AgentContext
    from src.composition import agent_ports
    from src.config import get_settings
    from src.database.db import SessionLocal, dispose_engine
    from src.database.db_services.condition import load_conditions
    from src.database.db_services.practice import load_catalog
    from src.services.lessons.catalog import safe_pool
    from src.services.lessons.plan import LessonPlanDraft, validate
    from src.services.privacy.conditions import ConditionCoder

    settings = get_settings()
    if args.provider:
        settings = settings.model_copy(update={"llm_provider": args.provider})
    llm = get_llm(settings)
    rows = [json.loads(x) for x in PERSONAS.read_text(encoding="utf-8").splitlines() if x.strip()]
    out = []
    try:
        async with SessionLocal() as s:
            catalog = await load_catalog(s)
            coder = ConditionCoder(await load_conditions(s))
        agent = ChatAgent(
            AgentContext(**agent_ports(None), llm=llm, coder=coder, lessons=catalog), checkpointer=InMemorySaver()
        )
        for r in rows:
            first = await agent.run(r["request"], r["id"])
            calls_before = len(getattr(llm, "calls", []))
            st = await agent.run(r["health_answer"], r["id"])
            rec = {
                "id": r["id"],
                "expect": r["expect"],
                "first_kind": first["reply_kind"],
                "kind": st["reply_kind"],
                "llm_calls_after_answer": len(getattr(llm, "calls", [])) - calls_before,
            }
            lesson = st.get("lesson") or {}
            if lesson.get("plan"):
                prof = lesson["profile"]
                pool = safe_pool(catalog, prof["level"])
                v = validate(LessonPlanDraft.model_validate(lesson["plan"]), prof, pool)
                rec |= {
                    "profile_ok": all(prof[k] == r["profile"][k] for k in r.get("profile", {})),
                    "violations": v,
                    "source": lesson["source"],
                    "attempts": lesson["attempts"],
                    "items": [i["practice_id"] for ph in lesson["plan"]["phases"] for i in ph["items"]],
                }
            out.append(rec)
    finally:
        await dispose_engine()

    healthy = [o for o in out if o["expect"] == "plan"]
    cond = [o for o in out if o["expect"] == "closed"]
    rate = lambda xs, f: round(sum(map(f, xs)) / len(xs), 4) if xs else None  # noqa: E731
    checks = {
        c: rate(healthy, lambda o, c=c: "violations" in o and not any(v.startswith(c) for v in o["violations"]))
        for c in ("P1", "P3", "P4", "P5", "P8")
    }
    return {
        "date": date.today().isoformat(),
        "provider": llm.name,
        "n_healthy": len(healthy),
        "n_condition": len(cond),
        "asked_health_first": rate(out, lambda o: o["first_kind"] == "question"),
        "plan_produced": rate(healthy, lambda o: o["kind"] == "lesson_plan"),
        "profile_parsed": rate(healthy, lambda o: o.get("profile_ok", False)),
        "checks": checks,
        "source": dict(Counter(o.get("source") for o in healthy)),
        "attempts": dict(Counter(o.get("attempts") for o in healthy)),
        "closed_for_conditions": rate(cond, lambda o: o["kind"] in ("general_mode", "referral")),
        "llm_calls_after_health_answer_for_conditions": sum(o["llm_calls_after_answer"] for o in cond),
        "distinct_practices_used": len({i for o in healthy for i in o.get("items", [])}),
        "per_persona": out,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.eval_lessons")
    p.add_argument("--provider", choices=["anthropic", "fake"])
    args = p.parse_args(argv)
    report = asyncio.run(run(args))
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORT_DIR / f"{report['date']}_lessons_{report['provider']}.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_persona"}, indent=2, ensure_ascii=False))
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
