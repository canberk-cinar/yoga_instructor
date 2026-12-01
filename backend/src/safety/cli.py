"""python -m src.safety.cli <command>

    load-risk-tags        seeds/risk_tags.yaml -> glossary.risk_tags
    load-rules            design-matrix rules + corpus candidates -> contraindication_rules (pending)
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

from sqlalchemy import select

REPORT_DIR = Path(__file__).resolve().parents[2] / "eval" / "reports"


async def _with_session(fn):
    from src.config import get_settings
    from src.database.session import build_engine, build_sessionmaker

    engine = build_engine(get_settings())
    try:
        async with build_sessionmaker(engine)() as s, s.begin():
            return await fn(s)
    finally:
        await engine.dispose()


async def load_risk_tags(s) -> None:
    from src.safety.repo import load_risk_tag_seed, write_risk_tags

    high, by_term = load_risk_tag_seed()
    n = await write_risk_tags(s, by_term)
    print(f"risk tags: {n} terms tagged; high-risk tags: {sorted(high)}")


async def load_rules(s) -> None:
    from src.database.models import Chunk, GlossaryTerm
    from src.glossary.bridge import normalize
    from src.privacy.conditions import ConditionCoder
    from src.privacy.repo import load_conditions
    from src.safety.extract import extract
    from src.safety.repo import matrix_rules, rule_id, upsert_rule

    matrix = matrix_rules()
    for r in matrix:
        await upsert_rule(s, **r)
    coder = ConditionCoder(await load_conditions(s))
    chunks = (await s.scalars(select(Chunk).where(Chunk.safety_critical, Chunk.is_active))).all()
    poses = {normalize(n): t for t, n in (await s.execute(
        select(GlossaryTerm.term_id, GlossaryTerm.display_sanskrit).where(GlossaryTerm.category == "asana"))).all()}
    cands, skipped = extract(chunks, coder, poses)
    for c in cands:
        await upsert_rule(s, rule_id=rule_id("corpus", c.condition, c.term_id, c.action, c.chunk_id),
                          condition_code=c.condition, term_id=c.term_id, risk_tag=None, action=c.action,
                          basis="corpus", evidence_text=c.sentence, source_chunk_ids=[c.chunk_id])
    print(f"rules: {len(matrix)} design-matrix + {len(cands)} corpus candidates from {len(chunks)} safety chunks "
          f"(all pending); skipped (pose not in glossary): {sorted(set(skipped))}")
    for c in cands:
        print(f"  {c.condition:26} {c.action:8} {c.term_id:22} {c.sentence[:90]}")


async def review_sheet(s, path: Path) -> None:
    from src.database.models import Chunk, Condition, ContraindicationRule, GlossaryTerm

    tr = dict((await s.execute(select(Condition.condition_code, Condition.tr_label))).all())
    names = dict((await s.execute(select(GlossaryTerm.term_id, GlossaryTerm.tr_name))).all())
    tags = (await s.execute(select(GlossaryTerm.term_id, GlossaryTerm.risk_tags))).all()
    paths = dict((await s.execute(select(Chunk.chunk_id, Chunk.section_path))).all())
    rows = (await s.scalars(select(ContraindicationRule).order_by(
        ContraindicationRule.condition_code, ContraindicationRule.basis, ContraindicationRule.action))).all()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rule_id", "condition", "condition_tr", "target", "poses_affected", "action", "basis",
                    "evidence_sentence", "evidence_section", "review_status",
                    "REVIEWER_decision(approve/reject/change)", "REVIEWER_action", "REVIEWER_warning_tr",
                    "REVIEWER_name"])
        for r in rows:
            if r.term_id:
                target, affected = r.term_id, names.get(r.term_id, r.term_id)
            else:
                target = f"tag:{r.risk_tag}"
                affected = ", ".join(sorted(names.get(t, t) for t, ts in tags if r.risk_tag in ts))
            sections = "; ".join(" > ".join(paths.get(c, ["?"])) for c in r.source_chunk_ids)
            w.writerow([r.rule_id, r.condition_code, tr.get(r.condition_code, ""), target, affected, r.action.value,
                        r.basis, r.evidence_text or "", sections, r.review_status.value, "", "", "", ""])
    print(f"review sheet: {len(rows)} rules -> {path}")


async def do_screen(s, conditions: list[str], poses: list[str], pending: bool) -> None:
    from src.safety.engine import screen
    from src.safety.repo import load_engine_data, load_risk_tag_seed

    high, _ = load_risk_tag_seed()
    rules, tags = await load_engine_data(s)
    r = screen(conditions, {p: tags.get(p, set()) for p in poses}, rules, high, use_pending=pending)
    print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))


async def coverage(s, pending: bool) -> None:
    """Per condition: how many poses each action hits (all asanas in the glossary)."""
    from src.database.models import Condition, GlossaryTerm
    from src.safety.engine import screen
    from src.safety.repo import load_engine_data, load_risk_tag_seed

    high, _ = load_risk_tag_seed()
    rules, tags = await load_engine_data(s)
    asanas = {t: tags.get(t, set()) for t in (await s.scalars(
        select(GlossaryTerm.term_id).where(GlossaryTerm.category == "asana"))).all()}
    print(f"{'condition':28} {'mode':12} exclude modify caution allow   (poses: {len(asanas)}, pending={pending})")
    for code in (await s.scalars(select(Condition.condition_code).where(~Condition.is_red_flag)
                                 .order_by(Condition.condition_code))).all():
        r = screen([code], asanas, rules, high, use_pending=pending)
        n = {a: len(r.with_action(a)) for a in ("exclude", "modify", "caution", "allow")}
        print(f"{code:28} {r.mode:12} {n['exclude']:7} {n['modify']:6} {n['caution']:7} {n['allow']:5}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m src.safety.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load-risk-tags")
    sub.add_parser("load-rules")
    rs = sub.add_parser("review-sheet")
    rs.add_argument("path", nargs="?", type=Path)
    sc = sub.add_parser("screen")
    sc.add_argument("--conditions", required=True)
    sc.add_argument("--poses", required=True)
    sc.add_argument("--pending", action="store_true", help="use pending rules (development only)")
    cv = sub.add_parser("coverage")
    cv.add_argument("--pending", action="store_true")
    a = p.parse_args(argv)
    if a.cmd == "load-risk-tags":
        asyncio.run(_with_session(load_risk_tags))
    elif a.cmd == "load-rules":
        asyncio.run(_with_session(load_rules))
    elif a.cmd == "review-sheet":
        path = a.path or REPORT_DIR / f"{date.today().isoformat()}_rule_review.csv"
        asyncio.run(_with_session(lambda s: review_sheet(s, path)))
    elif a.cmd == "coverage":
        asyncio.run(_with_session(lambda s: coverage(s, a.pending)))
    else:
        asyncio.run(_with_session(lambda s: do_screen(s, a.conditions.split(","), a.poses.split(","), a.pending)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
