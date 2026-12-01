"""Practice catalog for lesson planning: level, risk tags, posture, citation per pose.

Level comes from the corpus' "Classification and Level" section ("Basic seated forward
bend" -> beginner). The book's level is NOT a safety label: it calls Halasana and
Salamba Sarvangasana "Basic" — both inversions. The pool is filtered by risk tags first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Chunk, Document, GlossaryTerm
from src.glossary.bridge import normalize

LEVEL_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}
# Safe mode (../../plan.md §8.9): adults without conditions get only low-risk practice:
# no inversions, no deep back/forward bends, no deep twists, no breath retention / forceful
# breathing / heat; arm balances (fall risk) and loaded neck / head below heart excluded too.
SAFE_MODE_EXCLUDED_TAGS = {"inversion", "deep_backbend", "deep_forward_bend", "deep_twist", "breath_retention",
                           "forceful_breathing", "heated", "arm_balance", "neck_load", "head_below_heart"}
CLOSING = "savasana"
WARMUP_POSTURES = {"seated", "supine", "kneeling"}


def parse_level(text: str) -> str | None:
    """First words of the classification text. "Basic or intermediate" -> the higher one
    (conservative); no level word -> None (treated as intermediate by the pool)."""
    head = normalize(text)[:60]
    found = [lvl for word, lvl in (("advanced", "advanced"), ("intermediate", "intermediate"),
                                   ("basic", "beginner"), ("easy", "beginner")) if re.search(rf"\b{word}\b", head)]
    return max(found, key=LEVEL_RANK.__getitem__) if found else None


@dataclass(frozen=True, slots=True)
class Practice:
    term_id: str
    sanskrit: str
    tr_name: str
    en_name: str
    level: str | None
    tags: frozenset[str]
    posture: str | None
    citation_chunk_id: str | None  # the pose's classification chunk

    @property
    def level_rank(self) -> int:
        return LEVEL_RANK.get(self.level or "intermediate", 1)

    @property
    def warmup_ok(self) -> bool:
        if self.term_id == CLOSING:
            return False
        return self.level == "beginner" and (self.posture in WARMUP_POSTURES or self.term_id in ("tadasana", "samasthiti"))


async def load_catalog(session: AsyncSession) -> dict[str, Practice]:
    terms = (await session.execute(select(GlossaryTerm).where(GlossaryTerm.category == "asana"))).scalars().all()
    rows = (await session.execute(
        select(Chunk.chunk_id, Chunk.section_path, Chunk.content, Document.posture_group)
        .join(Document, Document.document_id == Chunk.document_id)
        .where(Chunk.is_active, func.cardinality(Chunk.section_path) == 2,
               Chunk.section_path[2].ilike("Classification%"))
    )).all()
    by_pose = {normalize(r.section_path[0]): r for r in rows}
    out = {}
    for t in terms:
        r = by_pose.get(normalize(t.display_sanskrit or ""))
        out[t.term_id] = Practice(
            t.term_id, t.display_sanskrit or t.term_id, t.tr_name, t.en_names[0] if t.en_names else t.term_id,
            parse_level(r.content) if r else None, frozenset(t.risk_tags),
            r.posture_group.value if r and r.posture_group else None, str(r.chunk_id) if r else None,
        )
    if CLOSING in out:  # "either very easy or very advanced": as a closing rest it is the easy one
        p = out[CLOSING]
        out[CLOSING] = Practice(p.term_id, p.sanskrit, p.tr_name, p.en_name, "beginner", p.tags, p.posture,
                                p.citation_chunk_id)
    return out


def safe_pool(catalog: dict[str, Practice], level: str) -> dict[str, Practice]:
    """Practices a healthy adult at `level` may get in safe mode; each must be citable."""
    rank = LEVEL_RANK[level]
    return {t: p for t, p in catalog.items()
            if p.citation_chunk_id and p.level_rank <= rank and not (p.tags & SAFE_MODE_EXCLUDED_TAGS)}
