import pytest

from src.services.safety.engine import Rule, screen

HIGH = {"inversion", "deep_backbend", "deep_twist", "breath_retention", "forceful_breathing", "heated"}
PRACTICES = {
    "salamba_sirsasana": {"inversion", "head_below_heart", "neck_load"},
    "uttanasana": {"head_below_heart", "deep_forward_bend"},
    "vrksasana": {"balance"},
    "ustrasana": {"deep_backbend"},
    "savasana": set(),
}


def rule(cond, action, *, tag=None, term=None, status="approved", mod=None, rid=None):
    return Rule(
        rid or f"{cond}-{tag or term}-{action}",
        cond,
        action,
        term_id=term,
        risk_tag=tag,
        review_status=status,
        modification_term_id=mod,
    )


def test_most_restrictive_action_wins_and_every_hit_is_traced():
    rules = [rule("hypertension", "caution", tag="head_below_heart"), rule("hypertension", "exclude", tag="inversion")]
    r = screen(["hypertension"], PRACTICES, rules, HIGH)
    d = r.decisions["salamba_sirsasana"]
    assert d.action == "exclude" and {x["action"] for x in d.reasons} == {"caution", "exclude"}
    assert r.decisions["uttanasana"].action == "caution"
    assert r.decisions["savasana"].action == "allow"
    assert r.mode == "conservative"  # ustrasana's deep_backbend is not reviewed for hypertension


def test_refer_beats_everything_and_modify_carries_alternative():
    rules = [
        rule("osteoporosis", "modify", tag="balance", mod="tadasana"),
        rule("pregnancy", "refer", term="vrksasana"),
    ]
    r = screen(["osteoporosis"], PRACTICES, rules, HIGH)
    assert (r.decisions["vrksasana"].action, r.decisions["vrksasana"].modification_term_id) == ("modify", "tadasana")
    r = screen(["osteoporosis", "pregnancy"], PRACTICES, rules, HIGH)
    assert r.decisions["vrksasana"].action == "refer" and r.decisions["vrksasana"].modification_term_id is None


def test_pending_rules_are_ignored_unless_enabled():
    rules = [rule("hypertension", "caution", tag="head_below_heart", status="pending")]
    off = screen(["hypertension"], PRACTICES, rules, HIGH)
    assert off.active_rules == 0 and off.uncovered_conditions == ["hypertension"]
    # the draft is not applied, but the combination it names is unjudged: conservative exclusion
    assert off.decisions["uttanasana"].action == "exclude"
    assert off.decisions["uttanasana"].reasons[0]["source"] == "conservative"
    on = screen(["hypertension"], PRACTICES, rules, HIGH, use_pending=True)
    assert on.decisions["uttanasana"].action == "caution"
    assert on.decisions["salamba_sirsasana"].action == "exclude"  # inversion still unreviewed -> conservative


def test_uncovered_condition_excludes_high_risk_tags_only():
    r = screen(["scoliosis"], PRACTICES, [rule("hypertension", "exclude", tag="inversion")], HIGH)
    assert r.mode == "conservative" and r.uncovered_conditions == ["scoliosis"]
    assert r.decisions["salamba_sirsasana"].action == "exclude"
    assert r.decisions["salamba_sirsasana"].reasons[0]["source"] == "conservative"
    assert r.decisions["vrksasana"].action == "allow"


def test_covered_and_uncovered_conditions_combine():
    rules = [rule("hypertension", "caution", tag="head_below_heart")]
    r = screen(["hypertension", "scoliosis"], PRACTICES, rules, HIGH)
    assert r.decisions["salamba_sirsasana"].action == "exclude"  # scoliosis uncovered -> inversion excluded
    assert r.decisions["uttanasana"].action == "caution"


def test_no_conditions_allows_everything():
    r = screen([], PRACTICES, [], HIGH)
    assert set(r.with_action("allow")) == set(PRACTICES) and r.mode == "rules"


@pytest.mark.parametrize("bad", [{"action": "forbid"}, {"term_id": None, "risk_tag": None}])
def test_invalid_rules_are_rejected(bad):
    kw = {"rule_id": "x", "condition": "c", "action": "exclude", "risk_tag": "inversion"} | bad
    with pytest.raises(ValueError):
        Rule(**kw)


def test_a_rule_for_one_tag_does_not_release_other_high_risk_tags():
    """Regression: with "conservative only for conditions without rules", one hypertension rule
    (inversions) made deep backbends allowed for hypertension."""
    rules = [rule("hypertension", "exclude", tag="inversion")]
    r = screen(["hypertension"], PRACTICES, rules, HIGH)
    assert r.decisions["ustrasana"].action == "exclude"
    assert r.decisions["ustrasana"].reasons[0]["source"] == "conservative"
    assert r.mode == "conservative"


def test_a_rule_on_the_practice_itself_counts_as_reviewed():
    rules = [rule("hypertension", "caution", term="ustrasana")]
    r = screen(["hypertension"], PRACTICES, rules, HIGH)
    assert r.decisions["ustrasana"].action == "caution"


def test_safe_mode_invariant_over_every_condition_and_pose():
    """With no approved rules (today), every pose carrying a high-risk tag is excluded for every
    coded condition, and no other pose is restricted — checked on the real seeds."""
    from src.services.privacy.conditions import load_seed
    from src.services.safety.seeds import load_risk_tag_seed

    high, tags = load_risk_tag_seed()
    from src.services.glossary.loader import load_yaml

    asanas = {t.term_id: tags.get(t.term_id, set()) for t in load_yaml()[1] if t.category == "asana"}
    for cond in load_seed()[1]:
        r = screen([cond.code], asanas, [], high)
        for term, ts in asanas.items():
            expected = "exclude" if ts & high else "allow"
            assert r.decisions[term].action == expected, (cond.code, term)
