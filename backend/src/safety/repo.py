"""Loading risk tags and rules; reading what the engine needs."""

from __future__ import annotations

import uuid
from pathlib import Path

import yaml
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import ContraindicationRule, GlossaryTerm
from src.safety.engine import Rule

SEEDS = Path(__file__).resolve().parents[2] / "seeds"
RISK_TAGS_PATH = SEEDS / "risk_tags.yaml"
MATRIX_PATH = SEEDS / "contraindication_rules.yaml"
_NS = uuid.UUID("6f1f3c2e-4b55-4c47-9a2f-0c6f6c1d8e11")


def load_risk_tag_seed(path: Path = RISK_TAGS_PATH) -> tuple[set[str], dict[str, set[str]]]:
    """(high-risk tags, term_id -> tags)."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    by_term: dict[str, set[str]] = {}
    for tag, terms in data["tags"].items():
        for t in terms:
            by_term.setdefault(t, set()).add(tag)
    return set(data["high_risk"]), by_term


def rule_id(basis: str, condition: str, target: str, action: str, chunk_id: str = "") -> uuid.UUID:
    return uuid.uuid5(_NS, f"{basis}|{condition}|{target}|{action}|{chunk_id}")


async def write_risk_tags(session: AsyncSession, by_term: dict[str, set[str]]) -> int:
    await session.execute(update(GlossaryTerm).values(risk_tags=[]))  # the seed is the source of truth
    for term, tags in by_term.items():
        await session.execute(update(GlossaryTerm).where(GlossaryTerm.term_id == term).values(risk_tags=sorted(tags)))
    return len(by_term)


async def upsert_rule(session: AsyncSession, **values) -> None:
    stmt = insert(ContraindicationRule).values(**values)
    keep = {k: v for k, v in values.items() if k != "rule_id"}
    # review_status / reviewed_* are not overwritten: a reviewer's decision survives reloads.
    await session.execute(stmt.on_conflict_do_update(index_elements=[ContraindicationRule.rule_id], set_=keep))


def matrix_rules(path: Path = MATRIX_PATH) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    out = []
    for r in data["rules"]:
        target = r.get("term") or f"tag:{r['risk_tag']}"
        out.append({"rule_id": rule_id("design_matrix", r["condition"], target, r["action"]),
                    "condition_code": r["condition"], "term_id": r.get("term"), "risk_tag": r.get("risk_tag"),
                    "action": r["action"], "basis": "design_matrix", "evidence_text": None, "source_chunk_ids": []})
    return out


async def load_engine_data(session: AsyncSession) -> tuple[list[Rule], dict[str, set[str]]]:
    """All rules (any status: the engine filters) and term_id -> risk tags."""
    rows = (await session.scalars(select(ContraindicationRule))).all()
    rules = [Rule(str(r.rule_id), r.condition_code, r.action.value, r.term_id, r.risk_tag, r.review_status.value,
                  r.basis, r.warning_key, r.modification_term_id, tuple(str(x) for x in r.source_chunk_ids))
             for r in rows]
    terms = (await session.execute(select(GlossaryTerm.term_id, GlossaryTerm.risk_tags))).all()
    return rules, {t: set(tags) for t, tags in terms}
