"""Practice catalog for lesson planning: level, risk tags, posture, citation per pose.

Level comes from the corpus' "Classification and Level" section ("Basic seated forward
bend" -> beginner). The book's level is NOT a safety label: it calls Halasana and
Salamba Sarvangasana "Basic" — both inversions. The pool is filtered by risk tags first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.services.glossary.bridge import normalize
from src.shared.constants import SAFE_MODE_EXCLUDED_TAGS

LEVEL_RANK = {"beginner": 0, "intermediate": 1, "advanced": 2}
# SAFE_MODE_EXCLUDED_TAGS (src/shared/constants.py): poses with these tags never enter a plan (§8.9).
CLOSING = "savasana"
WARMUP_POSTURES = {"seated", "supine", "kneeling"}


def parse_level(text: str) -> str | None:
    """First words of the classification text. "Basic or intermediate" -> the higher one
    (conservative); no level word -> None (treated as intermediate by the pool)."""
    head = normalize(text)[:60]
    found = [
        lvl
        for word, lvl in (
            ("advanced", "advanced"),
            ("intermediate", "intermediate"),
            ("basic", "beginner"),
            ("easy", "beginner"),
        )
        if re.search(rf"\b{word}\b", head)
    ]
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
        return self.level == "beginner" and (
            self.posture in WARMUP_POSTURES or self.term_id in ("tadasana", "samasthiti")
        )


def safe_pool(catalog: dict[str, Practice], level: str) -> dict[str, Practice]:
    """Practices a healthy adult at `level` may get in safe mode; each must be citable."""
    rank = LEVEL_RANK[level]
    return {
        t: p
        for t, p in catalog.items()
        if p.citation_chunk_id and p.level_rank <= rank and not (p.tags & SAFE_MODE_EXCLUDED_TAGS)
    }
