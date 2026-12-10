from datetime import date

import pytest

from src.services.training.generator import (
    WEEKS,
    ProgramInput,
    alternatives,
    available_equipment,
    candidates,
    generate,
)
from src.services.training.library import load_library
from src.services.training.progression import estimated_1rm, feedback, next_load
from src.shared.catalog import EQUIPMENT

MONDAY = date(2026, 12, 14)


def _input(**kw) -> ProgramInput:
    base = {
        "coach": "atlas", "goals": ("muscle",), "level": "mid", "days_per_week": 4, "session_minutes": 45, "place": "home",
        "equipment": frozenset({"dumbbell", "band", "mat", "bench"}), "pain_areas": frozenset(),
    }  # fmt: skip
    return ProgramInput(**{**base, **kw})


def test_library_is_consistent():
    lib = load_library()
    assert len(lib) >= 60
    for e in lib.values():
        assert e.needs <= set(EQUIPMENT) | {"cable", "machine"}, e.slug
        assert e.kind in {"strength", "mobility", "cardio"} and 1 <= e.level <= 3
        assert e.stress <= {"knee", "back", "shoulder", "neck", "wrist"}
        assert (e.reps is None) + (e.seconds is None) + (e.minutes is None) == 2, e.slug  # exactly one dose unit
        assert e.cues, e.slug


def test_generation_is_deterministic_and_fills_four_weeks():
    a, b = generate(_input(), MONDAY), generate(_input(), MONDAY)
    assert [(s.scheduled_on, s.day_type, [i.exercise for i in s.items]) for s in a] == [
        (s.scheduled_on, s.day_type, [i.exercise for i in s.items]) for s in b
    ]
    assert len(a) == 4 * WEEKS and {s.scheduled_on.weekday() for s in a} == {0, 1, 3, 4}
    assert [s.day_type for s in a[:4]] == ["upper", "lower", "upper", "lower"]


def test_only_available_equipment_and_allowed_levels():
    lib = load_library()
    avail = frozenset({"dumbbell", "mat"})
    for s in generate(_input(equipment=avail, level="new"), MONDAY):
        for i in s.items:
            assert lib[i.exercise].needs <= avail and lib[i.exercise].level == 1


def test_pain_areas_only_remove_options():
    lib = load_library()
    sessions = generate(_input(pain_areas=frozenset({"knee", "shoulder"})), MONDAY)
    for s in sessions:
        for i in s.items:
            assert not lib[i.exercise].stress & {"knee", "shoulder"}, i.exercise


def test_repeated_day_types_rotate_exercises():
    sessions = generate(_input(), MONDAY)
    uppers = [[i.exercise for i in s.items] for s in sessions if s.day_type == "upper"]
    assert uppers[0] != uppers[1]


def test_deload_week_has_fewer_sets():
    sessions = generate(_input(), MONDAY)
    first = next(s for s in sessions if s.day_type == "upper")
    last = [s for s in sessions if s.day_type == "upper"][-1]
    assert sum(i.sets for i in last.items) < sum(i.sets for i in first.items)


def test_strength_goal_means_fewer_reps_more_sets_on_loaded_lifts():
    gym = _input(place="gym", goals=("strength",), level="adv")
    squat = next(
        i for s in generate(gym, MONDAY) if s.day_type == "lower" for i in s.items if i.exercise == "back_squat"
    )
    assert squat.reps == 4 and squat.sets == 5 and squat.rest_s == 150


@pytest.mark.parametrize("coach", ["atlas", "tempo", "nova", "lina"])
@pytest.mark.parametrize("days", range(1, 8))
def test_every_coach_and_week_length_produces_sessions(coach, days):
    sessions = generate(_input(coach=coach, days_per_week=days, equipment=frozenset()), MONDAY)
    assert len(sessions) == days * WEEKS and all(s.items for s in sessions)


def test_runner_with_knee_pain_gets_low_impact_cardio():
    lib = load_library()
    sessions = generate(
        _input(coach="tempo", level="new", equipment=frozenset(), pain_areas=frozenset({"knee"})), MONDAY
    )
    kinds = {i.exercise for s in sessions for i in s.items if lib[i.exercise].kind == "cardio"}
    assert kinds and not any("run" in k for k in kinds)


def test_gym_has_everything():
    assert {"cable", "machine", "barbell"} <= available_equipment("gym", frozenset())
    assert available_equipment("home", frozenset({"mat"})) == {"mat"}


def test_alternatives_keep_the_pattern():
    avail = available_equipment("gym", frozenset())
    alts = alternatives("goblet_squat", avail, 3, frozenset(), exclude=set())
    assert alts and all(a.pattern == "squat" for a in alts) and "goblet_squat" not in {a.slug for a in alts}
    assert candidates("squat", frozenset(), 1, frozenset({"knee"})) == []


def test_progression_rules():
    assert next_load(80, 6) == 82.5 and next_load(80, 8) == 80 and next_load(80, 10) == 76
    assert next_load(None, 5) is None
    assert estimated_1rm(100, 5) > estimated_1rm(100, 3) > 0 == estimated_1rm(0, 10)
    assert feedback(9, None, []).adjustment == "Ağırlıklar %5 düşer"
    text = feedback(5, "tired", ["knee"]).text
    assert "2,5 kg" in text and "Yorgun" in text and "Diz" in text
