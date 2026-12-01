"""python -m scripts.safety <command>

(loading tags and rules: python seed_safety.py)
review-sheet [path]   CSV for the expert review of every rule (default eval/reports/<date>_rule_review.csv)
screen --conditions hypertension,pregnancy --poses salamba_sirsasana,vrksasana [--pending]
coverage [--pending]  per condition: poses excluded / modified / cautioned / allowed
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from datetime import date
from pathlib import Path

from src.config import EVAL_DIR

REPORT_DIR = EVAL_DIR / "reports"


async def _with_session(fn):
    from src.database.db import SessionLocal, dispose_engine

    try:
        async with SessionLocal() as db:
            return await fn(db)
    finally:
        await dispose_engine()


async def review_sheet(s, path: Path) -> None:
    from src.database.db_services.safety import review_data

    data = await review_data(s)
    rows, tr, names, tags, paths = data.rules, data.condition_tr, data.term_tr, data.term_tags, data.chunk_paths
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "rule_id",
                "condition",
                "condition_tr",
                "target",
                "poses_affected",
                "action",
                "basis",
                "evidence_sentence",
                "evidence_section",
                "review_status",
                "REVIEWER_decision(approve/reject/change)",
                "REVIEWER_action",
                "REVIEWER_warning_tr",
                "REVIEWER_name",
            ]
        )
        for r in rows:
            if r.term_id:
                target, affected = r.term_id, names.get(r.term_id, r.term_id)
            else:
                target = f"tag:{r.risk_tag}"
                affected = ", ".join(sorted(names.get(t, t) for t, ts in tags if r.risk_tag in ts))
            sections = "; ".join(" > ".join(paths.get(c, ["?"])) for c in r.source_chunk_ids)
            w.writerow(
                [
                    r.rule_id,
                    r.condition_code,
                    tr.get(r.condition_code, ""),
                    target,
                    affected,
                    r.action.value,
                    r.basis,
                    r.evidence_text or "",
                    sections,
                    r.review_status.value,
                    "",
                    "",
                    "",
                    "",
                ]
            )
    print(f"review sheet: {len(rows)} rules -> {path}")


async def do_screen(s, conditions: list[str], poses: list[str], pending: bool) -> None:
    from src.database.db_services.safety import load_engine_data
    from src.services.safety.engine import screen
    from src.services.safety.seeds import load_risk_tag_seed

    high, _ = load_risk_tag_seed()
    rules, tags = await load_engine_data(s)
    r = screen(conditions, {p: tags.get(p, set()) for p in poses}, rules, high, use_pending=pending)
    print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))


async def coverage(s, pending: bool) -> None:
    """Per condition: how many poses each action hits (all asanas in the glossary)."""
    from src.database.db_services.safety import asana_display_names, load_engine_data, non_red_flag_condition_codes
    from src.services.safety.engine import screen
    from src.services.safety.seeds import load_risk_tag_seed

    high, _ = load_risk_tag_seed()
    rules, tags = await load_engine_data(s)
    asanas = {t: tags.get(t, set()) for t in await asana_display_names(s)}
    print(f"{'condition':28} {'mode':12} exclude modify caution allow   (poses: {len(asanas)}, pending={pending})")
    for code in await non_red_flag_condition_codes(s):
        r = screen([code], asanas, rules, high, use_pending=pending)
        n = {a: len(r.with_action(a)) for a in ("exclude", "modify", "caution", "allow")}
        print(f"{code:28} {r.mode:12} {n['exclude']:7} {n['modify']:6} {n['caution']:7} {n['allow']:5}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.safety")
    sub = p.add_subparsers(dest="cmd", required=True)
    rs = sub.add_parser("review-sheet")
    rs.add_argument("path", nargs="?", type=Path)
    sc = sub.add_parser("screen")
    sc.add_argument("--conditions", required=True)
    sc.add_argument("--poses", required=True)
    sc.add_argument("--pending", action="store_true", help="use pending rules (development only)")
    cv = sub.add_parser("coverage")
    cv.add_argument("--pending", action="store_true")
    a = p.parse_args(argv)
    if a.cmd == "review-sheet":
        path = a.path or REPORT_DIR / f"{date.today().isoformat()}_rule_review.csv"
        asyncio.run(_with_session(lambda s: review_sheet(s, path)))
    elif a.cmd == "coverage":
        asyncio.run(_with_session(lambda s: coverage(s, a.pending)))
    else:
        asyncio.run(_with_session(lambda s: do_screen(s, a.conditions.split(","), a.poses.split(","), a.pending)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
