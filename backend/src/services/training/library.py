"""The exercise library (seeds/exercises.yaml), loaded once."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from src.config import BACKEND_DIR

LIBRARY_PATH = BACKEND_DIR / "seeds" / "exercises.yaml"
GYM_ONLY = frozenset({"cable", "machine"})


@dataclass(frozen=True, slots=True)
class Exercise:
    slug: str
    tr: str
    en: str
    pattern: str
    kind: str  # strength | mobility | cardio
    needs: frozenset[str]
    level: int
    stress: frozenset[str]
    sets: int
    reps: int | None = None
    seconds: int | None = None
    minutes: int | None = None
    zone: int | None = None
    cues: tuple[str, ...] = field(default=())

    @property
    def loadable(self) -> bool:
        """Free weights / machines: a load in kg makes sense for this movement."""
        return self.kind == "strength" and bool(self.needs & {"dumbbell", "barbell", "kettlebell", "machine", "cable"})


@lru_cache(maxsize=1)
def load_library() -> dict[str, Exercise]:
    raw = yaml.safe_load(LIBRARY_PATH.read_text(encoding="utf-8"))
    out: dict[str, Exercise] = {}
    for slug, e in raw["exercises"].items():
        dose = e["dose"]
        out[slug] = Exercise(
            slug=slug,
            tr=e["tr"],
            en=e["en"],
            pattern=e["pattern"],
            kind=e["kind"],
            needs=frozenset(e["needs"]),
            level=int(e["level"]),
            stress=frozenset(e["stress"]),
            sets=int(dose["sets"]),
            reps=dose.get("reps"),
            seconds=dose.get("seconds"),
            minutes=dose.get("minutes"),
            zone=dose.get("zone"),
            cues=tuple(e.get("cues", [])),
        )
    return out
