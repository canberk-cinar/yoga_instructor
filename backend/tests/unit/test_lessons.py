import itertools

import pytest

from src.agents.lesson_planner.nodes import plan_lesson
from src.agents.shared.llm_client import LLMResult, LLMUnavailableError
from src.services.lessons.catalog import parse_level, safe_pool
from src.services.lessons.plan import LessonPlanDraft, baseline_from_dicts, pool_dicts, validate
from src.services.lessons.profile import apply_defaults, extract, missing
from tests.fixtures.lesson_catalog import CATALOG


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("Basic seated forward bend", "beginner"),
        ("Easy standing pose", "beginner"),
        ("Intermediate arm balance", "intermediate"),
        ("Advanced seated split", "advanced"),
        ("Basic or intermediate prone backbend", "intermediate"),  # the higher one: conservative
        ("Asymmetrical standing balancing pose", None),
    ],
)
def test_parse_level(text, level):
    assert parse_level(text) == level


@pytest.mark.parametrize(
    ("text", "fields"),
    [
        (
            "Bana 20 dakikalık başlangıç seviyesi esneklik dersi hazırla",
            {"duration": 20, "level": "beginner", "goal": "flexibility"},
        ),
        ("Yarım saat, orta seviye, stres için", {"duration": 30, "level": "intermediate", "goal": "stress"}),
        ("yok", {"health": "none"}),
        ("I have no idea", {}),  # a bare "no" inside a sentence is not "no health issues"
        ("hiçbir sağlık sorunum yok, 45 dk", {"duration": 45, "health": "none"}),
        ("70 yaşındayım", {"health": "reported", "senior": True}),
    ],
)
def test_extract(text, fields):
    assert extract(text) == fields


def test_defaults_never_fill_health():
    profile, filled = apply_defaults({"goal": "sleep"})
    assert profile == {"goal": "sleep", "duration": 20, "level": "beginner"} and filled == ["duration", "level"]
    assert missing(profile) == ["health"]


def test_safe_pool_filters_tags_level_and_citation():
    beginner = safe_pool(CATALOG, "beginner")
    assert "halasana" not in beginner  # inversion, although the book calls it basic
    assert "sukhasana" not in beginner and "gomukhasana" not in beginner
    assert "bakasana" not in safe_pool(CATALOG, "advanced")  # arm balance
    assert "hanumanasana" in safe_pool(CATALOG, "advanced")


@pytest.mark.parametrize(
    ("duration", "level", "goal"),
    list(
        itertools.product(
            (10, 15, 20, 30, 45, 60, 90),
            ("beginner", "intermediate", "advanced"),
            ("flexibility", "strength", "stress", "sleep", "back", "balance", "general"),
        )
    ),
)
def test_baseline_is_valid_for_every_profile(duration, level, goal):
    profile = {"duration": duration, "level": level, "goal": goal, "health": "none"}
    pool = safe_pool(CATALOG, level)
    assert validate(baseline_from_dicts(profile, pool_dicts(pool)), profile, pool) == []


def _plan(*phases):
    return LessonPlanDraft(
        title="t",
        phases=[{"phase": ph, "items": [{"practice_id": t, "minutes": m} for t, m in its]} for ph, its in phases],
    )


PROFILE = {"duration": 20, "level": "beginner", "goal": "general", "health": "none"}
POOL = safe_pool(CATALOG, "beginner")


@pytest.mark.parametrize(
    ("plan", "code"),
    [
        (_plan(("warmup", [("tadasana", 4)]), ("asana", [("halasana", 12)]), ("savasana", [("savasana", 4)])), "P1"),
        (_plan(("warmup", [("tadasana", 4)]), ("asana", [("gomukhasana", 12)]), ("savasana", [("savasana", 4)])), "P1"),
        (_plan(("warmup", [("tadasana", 4)]), ("asana", [("trikonasana", 5)]), ("savasana", [("savasana", 4)])), "P3"),
        (_plan(("asana", [("trikonasana", 8), ("dandasana", 8)]), ("savasana", [("savasana", 4)])), "P4"),
        (_plan(("warmup", [("tadasana", 4)]), ("asana", [("savasana", 12)]), ("savasana", [("savasana", 4)])), "P4"),
    ],
)
def test_validator_catches_each_violation(plan, code):
    assert any(v.startswith(code) for v in validate(plan, PROFILE, POOL))


GOOD = _plan(
    ("warmup", [("tadasana", 4)]), ("asana", [("trikonasana", 6), ("dandasana", 6)]), ("savasana", [("savasana", 4)])
)
BAD = _plan(("warmup", [("tadasana", 4)]), ("asana", [("halasana", 12)]), ("savasana", [("savasana", 4)]))


class Scripted:
    name = "scripted"

    def __init__(self, *outcomes):
        self.outcomes, self.users = list(outcomes), []

    def model_for(self, tier):
        return "scripted"

    async def generate_structured(self, *, tier, system, user, schema, max_tokens=16000):
        self.users.append(user)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return LLMResult(parsed=out, model="scripted")


async def test_invalid_plan_is_revised_with_the_violations_as_feedback():
    llm = Scripted(BAD, GOOD)
    r = await plan_lesson(llm, PROFILE, POOL, "tr")
    assert (r.source, r.attempts) == ("llm", 2)
    assert "<violations>" in llm.users[1] and "halasana" in llm.users[1]
    assert "health" not in llm.users[0]  # the model never sees health information


async def test_three_invalid_plans_fall_back_to_the_baseline():
    r = await plan_lesson(Scripted(BAD, BAD, BAD), PROFILE, POOL, "tr")
    assert (r.source, r.attempts) == ("baseline", 3) and validate(r.plan, PROFILE, POOL) == []


async def test_llm_outage_falls_back_to_the_baseline():
    r = await plan_lesson(Scripted(LLMUnavailableError("down")), PROFILE, POOL, "tr")
    assert r.source == "baseline" and validate(r.plan, PROFILE, POOL) == []
