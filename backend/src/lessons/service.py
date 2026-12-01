"""Plan a lesson: LLM (strong tier) chooses from the safe pool; deterministic validation;
up to 2 revisions with the violations as feedback; otherwise the baseline plan, which is
valid by construction (and validated anyway). The LLM sees only the parsed profile —
duration, level, goal — never the user's text or health information.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from src.lessons.catalog import Practice
from src.lessons.plan import LessonPlanDraft, baseline_from_dicts, pool_dicts, validate
from src.llm.base import LLMError, LLMProvider, Tier

log = logging.getLogger(__name__)
MAX_REVISIONS = 2

PLANNER_PROMPT = """\
You plan yoga classes. You choose and order practices for one class from a pool you are \
given; the pool has already been filtered for safety and for the student's level, so you \
must use pool practices only, by their exact `term_id`. Never add a practice that is not in \
the pool, and do not write instructions, cues or health advice: only the structure.

Structure (required):
1. phase "warmup": 2-3 gentle practices, preferably ones with warmup_ok = true.
2. phase "asana": the main part, chosen to fit the student's goal; standing practices \
first, then kneeling and prone, then seated, then supine, so the class winds down.
3. phase "savasana": exactly one item, `savasana`, 3-10 minutes, at the very end.

Timing: every item 1-15 whole minutes; the sum of all items must equal the requested \
duration (a difference of up to 10 % is tolerated). Typical items take 2-3 minutes; a \
practice done on both sides counts as one item.

Goal hints: flexibility -> seated and kneeling hip and hamstring work; strength -> standing \
poses and arm support; stress and sleep -> slow, low, supine and seated practices; back -> \
gentle prone backbends and supine work; balance -> standing balances; general -> a mix.

Title: a short title in the language given in the context (Turkish "tr" or English "en"), \
without health claims.

The context is a JSON object with `profile` (duration in minutes, level, goal, language) \
and `pool` (term_id, name, level, posture, tags, warmup_ok). If you receive a list of \
violations from a previous attempt, return a corrected plan that fixes every one of them.

Example (format only) for a 20-minute beginner class with goal "flexibility", language "tr":
{"title": "Esneklik için nazik akış",
 "phases": [
  {"phase": "warmup", "items": [{"practice_id": "tadasana", "minutes": 2}, {"practice_id": "balasana", "minutes": 2}]},
  {"phase": "asana", "items": [{"practice_id": "virabhadrasana_ii", "minutes": 3},
                               {"practice_id": "trikonasana", "minutes": 3},
                               {"practice_id": "baddha_konasana", "minutes": 3},
                               {"practice_id": "dandasana", "minutes": 3}]},
  {"phase": "savasana", "items": [{"practice_id": "savasana", "minutes": 4}]}]}
Sum: 2 + 2 + 3 + 3 + 3 + 3 + 4 = 20 minutes. Every practice_id appears in the pool.
"""


@dataclass(slots=True)
class PlanResult:
    plan: LessonPlanDraft
    source: str  # llm | baseline
    attempts: int
    violations: list[list[str]] = field(default_factory=list)  # per attempt
    model: str | None = None


def _user_message(profile: dict, pool: dict[str, Practice], lang: str, feedback: list[str]) -> str:
    ctx = {"profile": {k: profile[k] for k in ("duration", "level", "goal")} | {"language": lang},
           "pool": list(pool_dicts(pool).values())}
    msg = f"<context>\n{json.dumps(ctx, ensure_ascii=False)}\n</context>"
    if feedback:
        msg += "\n\n<violations>\n" + "\n".join(f"- {v}" for v in feedback) + "\n</violations>"
    return msg


async def plan_lesson(llm: LLMProvider, profile: dict, pool: dict[str, Practice], lang: str) -> PlanResult:
    history: list[list[str]] = []
    feedback: list[str] = []
    for attempt in range(1, MAX_REVISIONS + 2):
        try:
            result = await llm.generate_structured(
                tier=Tier.strong, system=PLANNER_PROMPT, user=_user_message(profile, pool, lang, feedback),
                schema=LessonPlanDraft, max_tokens=4000,
            )
        except LLMError as exc:
            log.warning("lesson planner LLM failed (%s); using the baseline plan", type(exc).__name__)
            break
        violations = validate(result.parsed, profile, pool)
        history.append(violations)
        if not violations:
            return PlanResult(result.parsed, "llm", attempt, history, result.model)
        feedback = violations
    plan = baseline_from_dicts(profile, pool_dicts(pool))
    if problems := validate(plan, profile, pool):  # should never happen; fail closed if it does
        raise RuntimeError(f"baseline plan invalid: {problems}")
    return PlanResult(plan, "baseline", len(history), history)
