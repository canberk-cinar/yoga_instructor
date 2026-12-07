"""Contraindication engine (../../plan.md §8.3). Pure and deterministic: no DB, no LLM.

    screen(conditions, practices, rules) -> decision per practice + audit trail

1. Active rules: approved ones; pending ones only with `use_pending` (development).
2. For each practice, every active rule whose condition the user has and whose target is
   the practice itself or one of its risk tags applies.
3. The most restrictive action wins: refer > exclude > modify > caution > allow.
4. Conservative mode, per (condition, high-risk tag): a high-risk tag of a practice is
   excluded for a condition unless an active rule for that condition targets that tag or that
   practice — i.e. unless someone has reviewed the combination.
   The same holds for any tag or practice that a not-yet-judged rule names for the condition
   (pregnancy x prone): safe-mode testing showed these were allowed while awaiting review.
   This is narrower than §8.3 step 5 ("conservative only for conditions without rules"): with
   that reading, writing ONE rule for hypertension (inversions) silently allowed every other
   high-risk pose (deep backbends) for it — found by running the engine on the draft rules.
   With no approved rules at all (today) every stated condition is uncovered: the safe mode of §8.9.

The caller must fail closed if this raises (no plan, no personal advice).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Action = Literal["refer", "exclude", "modify", "caution", "allow"]
UNJUDGED = ("pending", "needs_changes")  # a rejected rule restricts nothing by itself
SEVERITY: dict[str, int] = {"refer": 4, "exclude": 3, "modify": 2, "caution": 1, "allow": 0}


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    condition: str
    action: str  # refer | exclude | modify | caution
    term_id: str | None = None
    risk_tag: str | None = None
    review_status: str = "pending"
    basis: str = "design_matrix"
    warning_key: str | None = None
    modification_term_id: str | None = None
    source_chunk_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.action not in ("refer", "exclude", "modify", "caution"):
            raise ValueError(f"bad action {self.action!r}")
        if not (self.term_id or self.risk_tag):
            raise ValueError("rule needs a term_id or a risk_tag")


@dataclass(slots=True)
class Decision:
    term_id: str
    action: Action = "allow"
    reasons: list[dict] = field(default_factory=list)  # audit trail: every rule / conservative hit
    modification_term_id: str | None = None
    warning_keys: list[str] = field(default_factory=list)

    def apply(self, action: str, reason: dict, modification: str | None = None, warning: str | None = None) -> None:
        self.reasons.append(reason | {"action": action})
        if warning:
            self.warning_keys.append(warning)
        if SEVERITY[action] > SEVERITY[self.action]:
            self.action = action  # type: ignore[assignment]
            self.modification_term_id = modification if action == "modify" else None


@dataclass(slots=True)
class ScreenResult:
    decisions: dict[str, Decision]
    uncovered_conditions: list[str]
    active_rules: int
    use_pending: bool

    @property
    def mode(self) -> str:
        conservative = any(r["source"] == "conservative" for d in self.decisions.values() for r in d.reasons)
        return "conservative" if conservative or self.uncovered_conditions else "rules"

    def with_action(self, *actions: str) -> list[str]:
        return [t for t, d in self.decisions.items() if d.action in actions]

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "use_pending": self.use_pending,
            "active_rules": self.active_rules,
            "uncovered_conditions": self.uncovered_conditions,
            "decisions": {
                t: {
                    "action": d.action,
                    "modification_term_id": d.modification_term_id,
                    "warning_keys": d.warning_keys,
                    "reasons": d.reasons,
                }
                for t, d in self.decisions.items()
            },
        }


def screen(
    conditions: list[str],
    practices: dict[str, set[str]],
    rules: list[Rule],
    high_risk_tags: set[str],
    *,
    use_pending: bool = False,
) -> ScreenResult:
    """`practices`: term_id -> its risk tags (an unknown practice should be passed with its
    tags looked up by the caller; a practice missing from the glossary gets no tags)."""
    allowed_status = {"approved", "pending"} if use_pending else {"approved"}
    active = [r for r in rules if r.review_status in allowed_status]
    conds = list(dict.fromkeys(conditions))
    covered = {r.condition for r in active}
    uncovered = [c for c in conds if c not in covered]
    by_condition: dict[str, list[Rule]] = {}
    for r in active:
        if r.condition in conds:
            by_condition.setdefault(r.condition, []).append(r)

    reviewed_targets: dict[str, set[str]] = {
        cond: {t for r in rs if (t := r.term_id or r.risk_tag)} for cond, rs in by_condition.items()
    }
    # Combinations a draft rule names but nobody has judged: drafts may restrict, never allow.
    drafted: dict[str, set[str]] = {}
    for r in rules:
        if r.review_status in UNJUDGED and r not in active:
            if target := r.term_id or r.risk_tag:
                drafted.setdefault(r.condition, set()).add(target)
    decisions = {}
    for term, tags in practices.items():
        d = Decision(term)
        for cond in conds:
            for r in by_condition.get(cond, []):
                if r.term_id == term or (r.risk_tag is not None and r.risk_tag in tags):
                    d.apply(
                        r.action,
                        {
                            "source": "rule",
                            "rule_id": r.rule_id,
                            "condition": cond,
                            "target": r.term_id or f"tag:{r.risk_tag}",
                            "status": r.review_status,
                            "basis": r.basis,
                        },
                        r.modification_term_id,
                        r.warning_key,
                    )
        for cond in conds:
            reviewed = reviewed_targets.get(cond, set())
            if term in reviewed:
                continue  # a rule judged this very practice for this condition
            drafts = drafted.get(cond, set())
            for tag in sorted((tags & (high_risk_tags | drafts)) - reviewed):
                d.apply("exclude", {"source": "conservative", "condition": cond, "target": f"tag:{tag}"})
            if term in drafts and term not in reviewed:
                d.apply("exclude", {"source": "conservative", "condition": cond, "target": term})
        decisions[term] = d
    return ScreenResult(decisions, uncovered, len(active), use_pending)
