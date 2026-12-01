"""Turkish -> English query bridge.

The corpus is English; users ask in Turkish ("Tekne pozu hangi seviyede?"). bge-m3
handles much of that, but not Turkish *names* of poses ("tekne" = Navasana / Boat
Pose) or the book's section vocabulary ("seviye" = Classification and Level).
The bridge finds glossary terms in the query and appends their English and
Sanskrit names, so both retrievers see the corpus vocabulary:

    "Tekne pozu hangi seviyede?"
 -> "Tekne pozu hangi seviyede? (Navasana; Boat Pose; classification and level)"

Matching is deliberately simple and deterministic (no model):
- normalize: Turkish-aware lowercasing (I/İ), then fold diacritics (ç->c, ş->s, ı->i,
  IAST ā->a) so "savasci" matches "savaşçı";
- tokens are compared in order; a query token may carry a Turkish suffix
  ("duruşunda" matches "duruşu", "vrksasana'da" matches "vrksasana") but only for
  alias tokens of 4+ letters, so short words do not over-match ("kol" vs "kolay");
- longest alias first, non-overlapping ("aşağı bakan köpek" before "köpek").
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_TR_FOLD = str.maketrans({"ı": "i", "ç": "c", "ğ": "g", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u"})
_TOKEN = re.compile(r"[a-z0-9]+")
_VOWELS = set("aeiou")
# final consonant softening before a vowel suffix: kulak -> kulağı (k->g after folding), kitap -> kitabı
_SOFTEN = {"k": "g", "p": "b", "t": "d"}
MIN_SUFFIX_STEM = 4
MAX_SUFFIX_LEN = 6


def normalize(text: str) -> str:
    """Turkish-aware lowercase + diacritic folding. 'Ağaç DURUŞU' -> 'agac durusu'."""
    text = text.replace("İ", "i").replace("I", "ı").lower().translate(_TR_FOLD)
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    # apostrophes separate Turkish suffixes from names: "vrksasana'da" -> vrksasana, da
    return _TOKEN.findall(normalize(text).replace("'", " ").replace("’", " "))


def _stems(alias_token: str) -> set[str]:
    """Forms a suffixed query token may start with."""
    stems = {alias_token}
    if alias_token[-1] in _VOWELS and len(alias_token) >= MIN_SUFFIX_STEM + 1:
        stems.add(alias_token[:-1])  # durusu -> durus (durusunda), pozu -> poz (pozunda)
    if alias_token[-1] in _SOFTEN:
        stems.add(alias_token[:-1] + _SOFTEN[alias_token[-1]])
    return stems


def token_matches(alias_token: str, query_token: str) -> bool:
    if alias_token == query_token:
        return True
    if len(alias_token) < MIN_SUFFIX_STEM:
        return False
    return any(
        query_token.startswith(stem) and len(query_token) - len(stem) <= MAX_SUFFIX_LEN
        for stem in _stems(alias_token)
    )


@dataclass(frozen=True, slots=True)
class Term:
    term_id: str
    category: str  # asana | concept
    tr_name: str
    en_names: tuple[str, ...]
    sanskrit: str | None = None
    aliases: tuple[tuple[str, str], ...] = ()  # (lang, surface form)

    def expansion(self) -> str:
        names = ([self.sanskrit] if self.sanskrit else []) + list(self.en_names)
        return "; ".join(dict.fromkeys(names))


@dataclass(frozen=True, slots=True)
class Match:
    term: Term
    alias: str
    start: int  # token positions in the query
    end: int


@dataclass(slots=True)
class QueryBridge:
    terms: list[Term]
    categories: frozenset[str] = frozenset({"asana", "concept"})
    _index: list[tuple[tuple[str, ...], Term, str]] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        seen = set()
        for term in self.terms:
            if term.category not in self.categories:
                continue
            for _, alias in term.aliases:
                toks = tuple(tokenize(alias))
                if toks and (toks, term.term_id) not in seen:
                    seen.add((toks, term.term_id))
                    self._index.append((toks, term, alias))
        self._index.sort(key=lambda e: -len(e[0]))  # longest alias first

    def match(self, query: str) -> list[Match]:
        return self.match_tokens(tokenize(query))

    def match_tokens(self, q: list[str]) -> list[Match]:
        """Match on already-tokenized text (callers that need token -> character spans)."""
        covered = [False] * len(q)
        found: list[Match] = []
        for toks, term, alias in self._index:
            n = len(toks)
            for start in range(len(q) - n + 1):
                if any(covered[start : start + n]):
                    continue
                if all(token_matches(a, b) for a, b in zip(toks, q[start : start + n], strict=True)):
                    found.append(Match(term, alias, start, start + n))
                    for i in range(start, start + n):
                        covered[i] = True
        found.sort(key=lambda m: m.start)
        return found

    def expand(self, query: str) -> tuple[str, list[Match]]:
        matches = self.match(query)
        terms = list(dict.fromkeys(m.term for m in matches))  # unique, in query order
        if not terms:
            return query, []
        additions = [t.expansion() for t in terms]
        return f"{query} ({'; '.join(additions)})", matches
