"""Ready-made lesson library (W9a): 12 lessons per branch, generated deterministically from the
draft movement lists in seeds/lesson_library.yaml (no AI, no randomness: same input, same library)."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.shared.catalog import BRANCHES

SEED = Path(__file__).resolve().parents[3] / "seeds" / "lesson_library.yaml"
PER_BRANCH = 12
SPECS = [("beginner", 30), ("intermediate", 45), ("advanced", 60), ("all", 45)]
EXTRA_SPECS = [("beginner", 45), ("intermediate", 60), ("all", 30), ("advanced", 45), ("beginner", 20), ("all", 60)]
LEVEL_TR = {"beginner": "Başlangıç", "intermediate": "Orta seviye", "advanced": "İleri seviye", "all": "Her seviye"}
MAIN_COUNT = {"beginner": 4, "intermediate": 5, "advanced": 8, "all": 4}
ONLINE_ONLY = {"meditasyon", "beslenme"}
IN_PERSON = {"yuzme", "tirmanis", "kosu", "bisiklet", "yerdov", "cocuk"}
NOTICE_TEXT = "Genel içeriktir, tıbbi tavsiye değildir. Sağlık durumu olan katılımcılar önce hekimine danışmalı."


@dataclass(frozen=True)
class LessonDraft:
    key: str
    branch: str
    variant: str
    level: str
    minutes: int
    place: str
    title: str
    blurb: str
    blocks: list[dict[str, Any]] = field(default_factory=list)
    notice: bool = False


def _moves(items: list[list[str]]) -> list[dict[str, str]]:
    return [{"name": n, "dose": d} for n, d in items]


def _place(branch: str) -> str:
    return "online" if branch in ONLINE_ONLY else "in_person" if branch in IN_PERSON else "both"


def build_lesson(branch: str, variant: str, level: str, minutes: int, offset: int, data: dict[str, Any]) -> LessonDraft:
    spec = data["branches"][branch]
    names = {b["slug"]: b for b in BRANCHES}[branch]
    variant_tr = next(v["tr"] for v in names["variants"] if v["slug"] == variant)
    main_all = spec["variants"][variant]
    count = min(len(main_all), MAIN_COUNT[level])
    start = offset % len(main_all)
    main = [main_all[(start + i) % len(main_all)] for i in range(count)]
    warm, cool = max(5, round(minutes * 0.2)), max(5, round(minutes * 0.15))
    blocks = [
        {"name": "Isınma", "minutes": warm, "moves": _moves(spec["warmup"])},
        {"name": "Ana bölüm", "minutes": minutes - warm - cool, "moves": _moves(main)},
        {"name": "Soğuma", "minutes": cool, "moves": _moves(spec["cooldown"])},
    ]
    notice = bool(spec.get("notice")) or variant in spec.get("notice_variants", [])
    blurb = f"{minutes} dakikalık {LEVEL_TR[level].lower()} {variant_tr} dersi: ısınma, ana bölüm ve soğuma."
    if notice:
        blurb += " " + NOTICE_TEXT
    return LessonDraft(
        key=f"{branch}:{variant}:{level}:{minutes}", branch=branch, variant=variant, level=level, minutes=minutes,
        place=_place(branch), title=f"{variant_tr} · {LEVEL_TR[level]}", blurb=blurb[:400], blocks=blocks, notice=notice,
    )  # fmt: skip


@lru_cache(maxsize=1)
def seed_data() -> dict[str, Any]:
    return yaml.safe_load(SEED.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def library() -> tuple[LessonDraft, ...]:
    data = seed_data()
    out: list[LessonDraft] = []
    for b in BRANCHES:
        variants = [v["slug"] for v in b["variants"]]
        combos = [(v, lvl, m) for lvl, m in SPECS for v in variants]
        combos += [(v, lvl, m) for lvl, m in EXTRA_SPECS for v in variants]
        seen: set[str] = set()
        picked = 0
        for i, (v, lvl, m) in enumerate(combos):
            key = f"{b['slug']}:{v}:{lvl}:{m}"
            if key in seen:
                continue
            seen.add(key)
            out.append(build_lesson(b["slug"], v, lvl, m, i, data))
            picked += 1
            if picked == PER_BRANCH:
                break
    return tuple(out)


def moves_of(blocks: list[dict[str, Any]]) -> list[str]:
    return [m["name"] for b in blocks for m in b.get("moves", [])]
