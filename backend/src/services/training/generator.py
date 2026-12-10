"""Deterministic program generator: the same profile and start date always give the same program.

A program is 4 weeks. Each coach has a week template per number of training days; each day type has
pattern slots; each slot gets the first suitable exercise in a fixed order, rotated between repeats
of the same day type so A/B days differ. Suitable = all needed equipment available, level at or
below the user's, and no overlap with the user's pain areas (pain only ever removes options).

No LLM: the coach's voice is in the fixed notes. An LLM may later reword notes, never pick exercises.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from src.services.training.library import GYM_ONLY, Exercise, load_library
from src.shared.catalog import EQUIPMENT

GENERATOR_VERSION = "gen-v1"
WEEKS = 4
LEVEL_RANK = {"new": 1, "mid": 2, "adv": 3}

# Weekday indices (0 = Monday) used for N training days a week: rest days spread between them.
TRAINING_DAYS = {
    1: [2],
    2: [0, 3],
    3: [0, 2, 4],
    4: [0, 1, 3, 4],
    5: [0, 1, 2, 4, 5],
    6: [0, 1, 2, 3, 4, 5],
    7: list(range(7)),
}

WEEK_TEMPLATES: dict[str, dict[int, list[str]]] = {
    "atlas": {
        1: ["full"], 2: ["full", "full"], 3: ["full", "full", "full"], 4: ["upper", "lower", "upper", "lower"],
        5: ["upper", "mobility", "lower", "full", "cardio"], 6: ["upper", "lower", "mobility", "upper", "lower", "cardio"],
        7: ["upper", "lower", "mobility", "upper", "lower", "cardio", "mobility"],
    },
    "tempo": {
        1: ["run_easy"], 2: ["run_easy", "run_long"], 3: ["run_easy", "run_interval", "run_long"],
        4: ["run_easy", "full", "run_interval", "run_long"], 5: ["run_easy", "full", "run_interval", "mobility", "run_long"],
        6: ["run_easy", "full", "run_interval", "mobility", "run_easy", "run_long"],
        7: ["run_easy", "full", "run_interval", "mobility", "run_easy", "run_long", "mobility"],
    },
    "nova": {
        1: ["full"], 2: ["full", "cardio"], 3: ["full", "cardio", "full"], 4: ["full", "cardio", "full", "mobility"],
        5: ["full", "cardio", "full", "cardio", "mobility"], 6: ["full", "cardio", "full", "cardio", "full", "mobility"],
        7: ["full", "cardio", "full", "cardio", "full", "mobility", "cardio"],
    },
    "lina": {
        1: ["mobility"], 2: ["mobility", "mobility"], 3: ["mobility", "full", "mobility"], 4: ["mobility", "full", "mobility", "mobility"],
        5: ["mobility", "full", "mobility", "cardio", "mobility"], 6: ["mobility", "full", "mobility", "cardio", "mobility", "mobility"],
        7: ["mobility", "full", "mobility", "cardio", "mobility", "mobility", "mobility"],
    },
}  # fmt: skip

SLOTS: dict[str, list[str | tuple[str, ...]]] = {
    "full": ["squat", "push_h", "hinge", "pull_h", "core", "carry", "lunge"],
    "upper": ["push_h", "pull_h", "push_v", "pull_v", "arms", "core"],
    "lower": ["squat", "hinge", "lunge", "glute", "calf", "core"],
    "mobility": [
        "mobility_spine",
        "mobility_hip",
        "mobility_shoulder",
        "mobility_full",
        "mobility_hip",
        "mobility_spine",
        "breath",
    ],
    "cardio": [("cardio_interval", "cardio_easy"), "core", "mobility_full"],
    "run_easy": [("run_easy", "cardio_easy"), "mobility_hip"],
    "run_interval": [("run_interval", "cardio_interval", "run_easy", "cardio_easy"), "mobility_full"],
    "run_long": [("run_long", "run_easy", "cardio_easy"), "mobility_hip"],
}

TITLES = {
    "full": "Tam Vücut", "upper": "Üst Vücut", "lower": "Alt Vücut", "mobility": "Mobilite & Esneme",
    "cardio": "Kondisyon", "run_easy": "Kolay Koşu", "run_interval": "Tempo Koşusu", "run_long": "Uzun Koşu",
}  # fmt: skip

NOTES = {
    "full": "Her harekette son 2 tekrar zorlasın ama formun bozulmasın.",
    "upper": "Kürek kemiklerini sabit tut; omuzda batma olursa hareketi bırak.",
    "lower": "Dizler ayak uçlarının yönünde kalsın; ısınmayı atlama.",
    "mobility": "Nefesle hareket et; esneme ağrıya dönmesin.",
    "cardio": "Konuşabileceğin tempoyla başla, aralıklarda kendini zorla.",
    "run_easy": "Rahat tempo: koşarken konuşabilmelisin.",
    "run_interval": "10 dakika ısın, aralıklardan sonra soğumayı atlama.",
    "run_long": "Haftanın en yavaş koşusu; süre tempodan önemli.",
}


@dataclass(frozen=True, slots=True)
class ProgramInput:
    coach: str
    goals: tuple[str, ...]
    level: str
    days_per_week: int
    session_minutes: int
    place: str
    equipment: frozenset[str]
    pain_areas: frozenset[str] = frozenset()


@dataclass(slots=True)
class ItemDraft:
    exercise: str
    sets: int
    reps: int | None = None
    seconds: int | None = None
    minutes: int | None = None
    zone: int | None = None
    rest_s: int = 0

    def as_dict(self) -> dict:
        return {k: v for k, v in {
            "exercise": self.exercise, "sets": self.sets, "reps": self.reps, "seconds": self.seconds,
            "minutes": self.minutes, "zone": self.zone, "rest_s": self.rest_s,
        }.items() if v is not None}  # fmt: skip


@dataclass(slots=True)
class SessionDraft:
    scheduled_on: date
    day_type: str
    title: str
    minutes: int
    note: str
    items: list[ItemDraft] = field(default_factory=list)


def available_equipment(place: str, equipment: frozenset[str]) -> frozenset[str]:
    """A gym has everything; at home only what the user ticked."""
    if place == "gym":
        return frozenset(EQUIPMENT) | GYM_ONLY
    if place == "both":
        return frozenset(EQUIPMENT) | GYM_ONLY  # sessions may be done at the gym
    return equipment


def candidates(pattern: str, avail: frozenset[str], level: int, pain: frozenset[str]) -> list[Exercise]:
    """Suitable exercises for a slot, best first: most specific equipment, highest allowed level, slug."""
    lib = load_library().values()
    ok = [e for e in lib if e.pattern == pattern and e.needs <= avail and e.level <= level and not (e.stress & pain)]
    return sorted(ok, key=lambda e: (-len(e.needs), -e.level, e.slug))


def _dose(ex: Exercise, goals: tuple[str, ...], level: int, week: int) -> ItemDraft:
    item = ItemDraft(ex.slug, ex.sets, ex.reps, ex.seconds, ex.minutes, ex.zone)
    if ex.kind == "strength":
        item.rest_s = 90
        if "strength" in goals and ex.reps and ex.loadable:
            item.reps, item.sets, item.rest_s = max(4, ex.reps - 4), ex.sets + 1, 150
        elif ({"fat", "cardio", "health"} & set(goals)) and ex.reps:
            item.reps, item.rest_s = min(20, ex.reps + 3), 45
        if level == 1:
            item.sets = min(item.sets, 3)
    if week == WEEKS:  # deload week: one set fewer
        item.sets = max(1, item.sets - 1)
    return item


def _slot_count(day_type: str, minutes: int) -> int:
    slots = len(SLOTS[day_type])
    if day_type.startswith("run") or day_type == "cardio":
        return slots
    per = 6 if day_type == "mobility" else 9
    return max(3, min(slots, minutes // per))


def generate(p: ProgramInput, start: date) -> list[SessionDraft]:
    """WEEKS weeks of sessions from `start` (inclusive); rest days have no session."""
    days = max(1, min(7, p.days_per_week))
    template = WEEK_TEMPLATES.get(p.coach, WEEK_TEMPLATES["atlas"])[days]
    weekdays = TRAINING_DAYS[days]
    level = LEVEL_RANK.get(p.level, 1)
    avail = available_equipment(p.place, p.equipment)
    seen: defaultdict[str, int] = defaultdict(int)  # repeats of a day type -> rotation
    sessions: list[SessionDraft] = []
    for offset in range(WEEKS * 7):
        day = start + timedelta(days=offset)
        if day.weekday() not in weekdays:
            continue
        week = offset // 7 + 1
        day_type = template[weekdays.index(day.weekday())]
        turn = seen[day_type]
        seen[day_type] += 1
        used: set[str] = set()
        items: list[ItemDraft] = []
        for slot in SLOTS[day_type][: _slot_count(day_type, p.session_minutes)]:
            patterns = slot if isinstance(slot, tuple) else (slot,)
            for pattern in patterns:
                pool = [e for e in candidates(pattern, avail, level, p.pain_areas) if e.slug not in used]
                if pool:
                    ex = pool[turn % len(pool)]
                    used.add(ex.slug)
                    items.append(_dose(ex, p.goals, level, week))
                    break
        sessions.append(
            SessionDraft(
                scheduled_on=day,
                day_type=day_type,
                title=TITLES[day_type],
                minutes=p.session_minutes,
                note=NOTES[day_type],
                items=items,
            )
        )
    return sessions


def alternatives(
    exercise: str, avail: frozenset[str], level: int, pain: frozenset[str], exclude: set[str]
) -> list[Exercise]:
    """Same-pattern options for a swap, suitable for this user."""
    current = load_library().get(exercise)
    if current is None:
        return []
    return [e for e in candidates(current.pattern, avail, level, pain) if e.slug != exercise and e.slug not in exclude]
