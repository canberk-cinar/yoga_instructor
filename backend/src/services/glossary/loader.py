"""Reads seeds/glossary.yaml into Terms (the YAML file is the source of truth; the
database holds a copy for review status and future use)."""

from __future__ import annotations

from pathlib import Path

import yaml

from src.config import BACKEND_DIR
from src.services.glossary.bridge import Term

SEED_PATH = BACKEND_DIR / "seeds" / "glossary.yaml"
CATEGORIES = {"asana", "concept"}
_POSE_WORDS = ("pozu", "duruşu")


def _with_pose_word_variants(alias: str) -> list[str]:
    """'ağaç duruşu' -> also 'ağaç pozu' (Turkish uses both for the same pose)."""
    out = [alias]
    for a, b in (_POSE_WORDS, _POSE_WORDS[::-1]):
        # case-insensitive: seed names are title case ("Ağaç Duruşu")
        if alias.lower().endswith(" " + a):
            out.append(alias[: -len(a)] + b)
    return out


def terms_from_dict(data: dict) -> tuple[int, list[Term]]:
    version = int(data["version"])
    terms: list[Term] = []
    seen: set[str] = set()
    for raw in data["terms"]:
        term_id, category = raw["id"], raw["category"]
        if term_id in seen:
            raise ValueError(f"duplicate glossary id {term_id!r}")
        if category not in CATEGORIES:
            raise ValueError(f"{term_id}: unknown category {category!r}")
        seen.add(term_id)
        en = tuple(raw.get("en") or ())
        sanskrit = raw.get("sanskrit")
        extra = raw.get("aliases") or {}
        aliases: list[tuple[str, str]] = []
        for tr in [raw["tr"], *extra.get("tr", [])]:
            aliases += [("tr", a) for a in _with_pose_word_variants(tr)]
        aliases += [("en", a) for a in [*en, *extra.get("en", [])]]
        if sanskrit:
            aliases += [("sa", a) for a in [sanskrit, *extra.get("sa", [])]]
        terms.append(
            Term(
                term_id=term_id,
                category=category,
                tr_name=raw["tr"],
                en_names=en,
                sanskrit=sanskrit,
                aliases=tuple(dict.fromkeys(aliases)),
            )
        )
    return version, terms


def load_yaml(path: Path = SEED_PATH) -> tuple[int, list[Term]]:
    return terms_from_dict(yaml.safe_load(path.read_text(encoding="utf-8")))
