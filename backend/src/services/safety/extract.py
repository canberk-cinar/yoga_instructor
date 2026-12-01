"""Rule candidates from the corpus' Cautions / Obstacles chunks (deterministic).

The design (../../plan.md §8.3) extracts candidates with an LLM. Measured first: in the 60
safety chunks the condition coder finds 40 sentences, but most are anatomy, not conditions
("Weakness in hamstrings", "stabilizing for the sacroiliac joint"). Real rule sentences have
the form "People with <condition> should <action>". So a candidate needs BOTH a coded
condition AND that pattern; the action is read from the verb. Recall is low by design;
an LLM pass can add candidates later. Every candidate is pending.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.services.glossary.bridge import normalize
from src.services.privacy.conditions import ConditionCoder

_SUBJECT = re.compile(
    r"\b(people|those|students|anyone|someone|individuals|persons|practitioners)\s+"
    r"(with|who have|suffering from)\b",
    re.I,
)
_ACTIONS = [  # first match wins, most restrictive first
    ("exclude", re.compile(r"\b(avoid|should not|must not|shouldn't|contraindicat|do not|don't)", re.I)),
    ("modify", re.compile(r"\b(wall|support|prop|chair|modif|instead|bent knees)", re.I)),
    ("caution", re.compile(r"\b(cautio|gradual|slowly|careful|only if|gently)", re.I)),
]
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True, slots=True)
class Candidate:
    condition: str
    term_id: str
    action: str
    sentence: str
    chunk_id: str
    section_path: tuple[str, ...]


def action_of(sentence: str) -> str:
    for action, rx in _ACTIONS:
        if rx.search(sentence):
            return action
    return "caution"


def extract(chunks: list, coder: ConditionCoder, pose_ids: dict[str, str]) -> tuple[list[Candidate], list[str]]:
    """`chunks`: safety-critical chunks; `pose_ids`: normalized display name -> glossary term_id.
    Returns (candidates, skipped section paths whose pose is not in the glossary)."""
    out, skipped = [], []
    for ch in chunks:
        term = pose_ids.get(normalize(ch.section_path[0]))
        for sentence in _SENTENCE.split(ch.content):
            if not _SUBJECT.search(sentence):
                continue
            codes = list(dict.fromkeys(h.code for h in coder.find(sentence)))
            if not codes:
                continue
            if term is None:
                skipped.append(" > ".join(ch.section_path))
                continue
            for code in codes:
                out.append(
                    Candidate(
                        code, term, action_of(sentence), sentence.strip(), str(ch.chunk_id), tuple(ch.section_path)
                    )
                )
    return out, skipped
