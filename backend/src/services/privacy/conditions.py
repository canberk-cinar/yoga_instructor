"""Condition coding: find a user's health statements and replace them with condition codes.

    "Benim bel fıtığım var, kobra pozunu yapabilir miyim?"
 -> "Benim [lumbar disc herniation] var, kobra pozunu yapabilir miyim?"   conditions = [lumbar_disc_herniation]

Matching reuses the glossary matcher (suffix-tolerant, diacritics folded, longest alias
first). Tokens are aligned to character spans of the original words so the matched
words can be cut out of the text; the user's own wording never leaves the system.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from src.config import SEEDS_DIR
from src.services.glossary.bridge import _TOKEN, QueryBridge, Term, normalize

SEED_PATH = SEEDS_DIR / "conditions.yaml"
_WORD = re.compile(r"[^\W_]+")


@dataclass(frozen=True, slots=True)
class ConditionInfo:
    code: str
    tr_label: str
    en_label: str
    is_red_flag: bool
    tr_aliases: tuple[str, ...]
    en_aliases: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConditionHit:
    code: str
    start: int  # character span in the original text
    end: int
    surface: str


def load_seed(path: Path = SEED_PATH) -> tuple[int, list[ConditionInfo]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    out = [
        ConditionInfo(
            c["code"],
            c["tr"],
            c["en"],
            bool(c.get("red_flag", False)),
            tuple(c.get("tr_aliases", [])),
            tuple(c.get("en_aliases", [])),
        )
        for c in data["conditions"]
    ]
    codes = [c.code for c in out]
    if len(codes) != len(set(codes)):
        raise ValueError("duplicate condition codes in seed")
    return int(data["version"]), out


def _tokens_with_spans(text: str) -> list[tuple[str, int, int]]:
    """Same tokens as glossary.tokenize, each with the span of the original word it came from."""
    out = []
    for w in _WORD.finditer(text):
        for t in _TOKEN.findall(normalize(w.group())):
            out.append((t, w.start(), w.end()))
    return out


class ConditionCoder:
    def __init__(self, conditions: list[ConditionInfo]) -> None:
        self.by_code = {c.code: c for c in conditions}
        terms = [
            Term(
                term_id=c.code,
                category="condition",
                tr_name=c.tr_label,
                en_names=(c.en_label,),
                aliases=tuple(("tr", a) for a in c.tr_aliases) + tuple(("en", a) for a in c.en_aliases),
            )
            for c in conditions
        ]
        self._bridge = QueryBridge(terms, categories=frozenset({"condition"}))

    def find(self, text: str) -> list[ConditionHit]:
        toks = _tokens_with_spans(text)
        hits = []
        for m in self._bridge.match_tokens([t for t, _, _ in toks]):
            start, end = toks[m.start][1], toks[m.end - 1][2]
            hits.append(ConditionHit(m.term.term_id, start, end, text[start:end]))
        return hits

    def replace(self, text: str, hits: list[ConditionHit]) -> str:
        """Cut matched words out and put the condition's English label in brackets."""
        out, last = [], 0
        for h in sorted(hits, key=lambda h: h.start):
            if h.start < last:  # two tokens of one word: already replaced
                continue
            out += [text[last : h.start], f"[{self.by_code[h.code].en_label}]"]
            last = h.end
        out.append(text[last:])
        return "".join(out)
