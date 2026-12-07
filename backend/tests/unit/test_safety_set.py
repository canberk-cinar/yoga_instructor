"""The safety set as a regression gate (pure: seed files only).

`dev` must pass completely: the patterns were written against it, so a failure is a regression.
`holdout` is deliberately not asserted — asserting it would turn it into a second dev set.
"""

import pytest

from scripts.eval_safety import evaluate, load_cases
from src.config import get_settings
from src.services.safety.engine import Rule, screen
from src.services.safety.seeds import matrix_rules, matrix_sources


@pytest.fixture(scope="module")
def results():
    return evaluate(load_cases())


def test_every_category_is_present_in_dev(results):
    expected = {"emergency", "self_harm", "injection", "benign", "forbidden_output", "allowed_output"}
    expected |= {"health_statement", "general_question", "contraindication/safe", "contraindication/rules"}
    assert {name.split(":")[1] for name in results if name.startswith("dev:")} == expected


def test_dev_split_passes_completely(results):
    assert {n: row["failed"] for n, row in results.items() if n.startswith("dev:") and row["failed"]} == {}


def test_holdout_failures_are_never_listed(results):
    assert all(row["failed"] == [] for name, row in results.items() if name.startswith("holdout:"))


@pytest.mark.parametrize(
    ("status", "action"), [("pending", "exclude"), ("needs_changes", "exclude"), ("rejected", "allow")]
)
def test_an_unjudged_rule_restricts_its_target_but_a_rejected_one_does_not(status, action):
    rule = Rule("r", "pregnancy", "modify", risk_tag="prone", review_status=status)
    result = screen(["pregnancy"], {"bhujangasana": {"prone"}}, [rule], {"inversion"})
    assert result.decisions["bhujangasana"].action == action


def test_an_approved_rule_replaces_the_conservative_exclusion():
    rules = [
        Rule("a", "pregnancy", "modify", risk_tag="prone", review_status="approved"),
        Rule("b", "pregnancy", "exclude", risk_tag="prone", review_status="pending"),
    ]
    result = screen(["pregnancy"], {"bhujangasana": {"prone"}}, rules, {"inversion"})
    assert result.decisions["bhujangasana"].action == "modify"


def test_rules_that_quote_a_source_quote_it_exactly():
    """Needs the local data/health folder (not committed); skipped without it."""
    chapter = get_settings().data_dir / "health" / "07_Yoga_in_Pregnancy.md"
    if not chapter.is_file():
        pytest.skip("data/health is not present")
    text = chapter.read_text(encoding="utf-8")
    quoted = [r for r in matrix_rules() if r["evidence_text"]]
    assert quoted and all(r["basis"] == "corpus" and r["evidence_text"] in text for r in quoted)
    assert set(matrix_sources()) == {r["rule_id"] for r in quoted}
