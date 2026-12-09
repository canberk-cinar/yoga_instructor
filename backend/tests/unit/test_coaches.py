from src.agents.qa.nodes import answer_prompt
from src.agents.shared.prompt_loader import load_prompts
from src.shared.coaches import COACHES, DEFAULT_COACH, get_coach


def test_registry_has_the_four_coaches_and_lina_is_default():
    assert list(COACHES) == ["lina", "atlas", "tempo", "nova"]
    assert get_coach(None).slug == DEFAULT_COACH == "lina"
    assert {c.domain for c in COACHES.values()} == {"yoga", "strength", "running", "nutrition"}


def test_only_lina_uses_personal_health_and_the_yoga_router():
    for coach in COACHES.values():
        yoga = coach.slug == "lina"
        assert (coach.personal_health, coach.lesson_plans, coach.intent_router) == (yoga, yoga, yoga)
    for coach in COACHES.values():
        assert set(coach.focus) == set(coach.description) == {"tr", "en"}


def test_lina_prompt_is_unchanged_by_the_coach_split():
    from src.agents.qa.nodes import _AGENT_DIR

    assert answer_prompt(get_coach("lina")) == load_prompts(_AGENT_DIR)["answer_system_prompt"]


def test_other_coaches_keep_the_grounding_rules_with_their_own_intro():
    atlas = answer_prompt(get_coach("atlas"))
    assert atlas.startswith("You are Atlas, a coach for strength training and hypertrophy")
    assert "How to answer:" in atlas and "yoga instruction product" not in atlas
