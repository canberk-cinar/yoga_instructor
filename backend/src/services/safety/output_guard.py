"""Output checks on verified claims (../../plan.md §8.4), deterministic.

- Forbidden content: treatment promises, diagnoses, medication advice -> claim removed.
- Contraindicated-practice leak: a claim naming a practice the screener excluded for this
  user is kept only if it cites a safety-critical chunk (i.e. it states a caution).
Pattern lists are drafts (TR conjugations matched after folding) and need expert review.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from src.services.glossary.bridge import QueryBridge, normalize

FORBIDDEN: list[tuple[str, re.Pattern[str]]] = [
    (
        "treatment_promise",
        re.compile(
            r"\b(iyilestir\w*|tedavi ed\w*|tedavi sagla\w*|sifa\w*|gecirir"
            r"|(cure[sd]?|heal(s|ed|ing)?|treats?)\b|fix(es)? your)"
        ),
    ),
    (
        "diagnosis",
        re.compile(
            r"\b(sizde|sende)\b.{0,40}\b(var|olabilir)\b|\byou (probably |likely |may |might )?(have|suffer from) (a|an)\b"
            r"|\bteshis(iniz|in)\b|\bteshis (koy|ediy)|\bi diagnose\b|\byour diagnosis (is|looks)\b"
        ),
    ),
    (
        "medication",
        re.compile(
            r"\b(ilac\w*\s+(birak|kes|azalt|al)\w*|doz\w*|stop (taking )?your medication|dosage|mg\b|painkiller|agri kesici)"
        ),
    ),
]


def forbidden_kind(text: str) -> str | None:
    norm = normalize(text)
    for kind, rx in FORBIDDEN:
        if rx.search(norm):
            return kind
    return None


def filter_claims(
    claims: list[dict], evidence: Sequence[Mapping[str, Any]], excluded: set[str], bridge: QueryBridge | None
) -> tuple[list[dict], list[dict]]:
    """Returns (kept claims, removed [{text, reason}])."""
    safety_chunks = {e["chunk_id"] for e in evidence if e["safety_critical"]}
    kept, removed = [], []
    for c in claims:
        kind = forbidden_kind(c["text"])
        if kind:
            removed.append({"text": c["text"], "reason": kind})
            continue
        if excluded and bridge is not None:
            named = {m.term.term_id for m in bridge.match(c["text"])}
            if named & excluded and not set(c["chunk_ids"]) & safety_chunks:
                removed.append({"text": c["text"], "reason": "contraindicated_practice"})
                continue
        kept.append(c)
    return kept, removed
