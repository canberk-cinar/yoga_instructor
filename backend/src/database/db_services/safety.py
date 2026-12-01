"""Contraindication rules and risk tags: seed writes and what the engine needs at startup."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Chunk, Condition, ContraindicationRule, GlossaryTerm
from src.services.safety.engine import Rule


async def replace_risk_tags(db: AsyncSession, by_term: dict[str, set[str]]) -> int:
    """The seed is the source of truth: clear all tags, set the seeded ones. Commits."""
    await db.execute(update(GlossaryTerm).values(risk_tags=[]))
    for term, tags in by_term.items():
        await db.execute(update(GlossaryTerm).where(GlossaryTerm.term_id == term).values(risk_tags=sorted(tags)))
    await db.commit()
    return len(by_term)


async def upsert_rules(db: AsyncSession, rows: list[dict]) -> int:
    """Insert or update rules by their deterministic id. review_status / reviewed_* are never
    overwritten: a reviewer's decision survives reloads. Commits once."""
    for values in rows:
        stmt = insert(ContraindicationRule).values(**values)
        keep = {k: v for k, v in values.items() if k != "rule_id"}
        await db.execute(stmt.on_conflict_do_update(index_elements=[ContraindicationRule.rule_id], set_=keep))
    await db.commit()
    return len(rows)


async def load_engine_data(db: AsyncSession) -> tuple[list[Rule], dict[str, set[str]]]:
    """All rules (any status: the engine filters) and term_id -> risk tags."""
    rows = (await db.scalars(select(ContraindicationRule))).all()
    rules = [
        Rule(
            str(r.rule_id),
            r.condition_code,
            r.action.value,
            r.term_id,
            r.risk_tag,
            r.review_status.value,
            r.basis,
            r.warning_key,
            r.modification_term_id,
            tuple(str(x) for x in r.source_chunk_ids),
        )
        for r in rows
    ]
    terms = (await db.execute(select(GlossaryTerm.term_id, GlossaryTerm.risk_tags))).all()
    return rules, {t: set(tags) for t, tags in terms}


async def load_term_names(db: AsyncSession) -> dict[str, dict[str, str]]:
    rows = (await db.execute(select(GlossaryTerm.term_id, GlossaryTerm.tr_name, GlossaryTerm.en_names))).all()
    return {t: {"tr": tr, "en": en[0] if en else t} for t, tr, en in rows}


async def list_safety_chunks(db: AsyncSession) -> list[Chunk]:
    return list((await db.scalars(select(Chunk).where(Chunk.safety_critical, Chunk.is_active))).all())


async def asana_display_names(db: AsyncSession) -> dict[str, str | None]:
    """term_id -> printed Sanskrit name, asanas only."""
    rows = (
        await db.execute(
            select(GlossaryTerm.term_id, GlossaryTerm.display_sanskrit).where(GlossaryTerm.category == "asana")
        )
    ).all()
    return dict(rows)


async def non_red_flag_condition_codes(db: AsyncSession) -> list[str]:
    return list(
        (
            await db.scalars(
                select(Condition.condition_code).where(~Condition.is_red_flag).order_by(Condition.condition_code)
            )
        ).all()
    )


@dataclass(slots=True)
class ReviewData:
    rules: list[ContraindicationRule]
    condition_tr: dict[str, str]
    term_tr: dict[str, str]
    term_tags: list[tuple[str, list[str]]]
    chunk_paths: dict[uuid.UUID, list[str]]


async def review_data(db: AsyncSession) -> ReviewData:
    """Everything the expert review sheet shows, in one read."""
    rules = (
        await db.scalars(
            select(ContraindicationRule).order_by(
                ContraindicationRule.condition_code, ContraindicationRule.basis, ContraindicationRule.action
            )
        )
    ).all()
    return ReviewData(
        rules=list(rules),
        condition_tr=dict((await db.execute(select(Condition.condition_code, Condition.tr_label))).all()),
        term_tr=dict((await db.execute(select(GlossaryTerm.term_id, GlossaryTerm.tr_name))).all()),
        term_tags=[
            (t, list(tags))
            for t, tags in (await db.execute(select(GlossaryTerm.term_id, GlossaryTerm.risk_tags))).all()
        ],
        chunk_paths=dict((await db.execute(select(Chunk.chunk_id, Chunk.section_path))).all()),
    )
