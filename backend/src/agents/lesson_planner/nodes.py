"""Lesson planner: profile intake + a lesson plan in safe mode (../../plan.md §2.4, §8.9).

- profile_intake: duration / level / goal / health over at most 2 question rounds, as ordinary
  turns (not LangGraph interrupt(): every answer then still passes the gate, and no raw resume
  value is checkpointed). Deterministic and local: only parsed fields are kept. Health is never
  defaulted; reported health, pregnancy or 65+ closes the plan (safe mode).
- lesson_planner: the strong model chooses and orders practices from the safe pool only
  (services/lessons/catalog.py), sees duration / level / goal and nothing else; every plan is
  validated (P1/P3/P4/P5/P8), revised at most twice with the violations as feedback, else the
  deterministic baseline plan is used. The node renders the plan with citations.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from langgraph.runtime import Runtime

from src.agents.shared.llm_client import LLMError, LLMProvider, Tier
from src.agents.shared.prompt_loader import get_agent_dir, load_prompts
from src.agents.shared.runtime import AgentContext, lang_of, node_error, traced
from src.agents.state import AgentState
from src.services.glossary.bridge import normalize
from src.services.lessons import profile as intake_rules
from src.services.lessons.catalog import Practice, safe_pool
from src.services.lessons.plan import LessonPlanDraft, baseline_from_dicts, pool_dicts, validate
from src.services.lessons.plan import render as render_plan
from src.services.safety.output_guard import forbidden_kind

_AGENT_DIR = get_agent_dir(__file__)
log = logging.getLogger(__name__)
MAX_REVISIONS = 2
_CANCEL = {"iptal", "vazgec", "vazgectim", "bosver", "cancel", "stop", "nevermind"}


def _text(key: str, lang: str) -> Any:
    return load_prompts(_AGENT_DIR, lang)[key]


def questions(fields: list[str], lang: str) -> str:
    texts = _text("questions", lang)
    return "\n".join(f"- {texts[f]}" for f in fields[: intake_rules.MAX_QUESTIONS])


# --- planning (LLM + validation) -------------------------------------------------------------


@dataclass(slots=True)
class PlanResult:
    plan: LessonPlanDraft
    source: str  # llm | baseline
    attempts: int
    violations: list[list[str]] = field(default_factory=list)  # per attempt
    model: str | None = None


def _user_message(profile: dict, pool: dict[str, Practice], lang: str, feedback: list[str]) -> str:
    ctx = {
        "profile": {k: profile[k] for k in ("duration", "level", "goal")} | {"language": lang},
        "pool": list(pool_dicts(pool).values()),
    }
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
                tier=Tier.strong,
                system=load_prompts(_AGENT_DIR)["system_prompt"],
                user=_user_message(profile, pool, lang, feedback),
                schema=LessonPlanDraft,
                max_tokens=4000,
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


# --- nodes ------------------------------------------------------------------------------


@traced("profile_intake")
async def profile_intake(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    lang = lang_of(state)
    intake = state.get("intake") or {}
    if intake.get("active") and normalize(ctx.message).strip(" .!") in _CANCEL:
        return {"reply": _text("intake_cancelled", lang), "reply_kind": "question", "intake": {}}
    profile = {**intake.get("profile", {}), **intake_rules.extract(ctx.message)}
    if state.get("privacy", {}).get("personal_health") or intake.get("profile", {}).get("health") == "reported":
        profile["health"] = "reported"  # sticky: a later "yok" does not undo it
    if profile.get("health") == "reported":
        return {"reply": _text("lesson_health_closed", lang), "reply_kind": "general_mode", "intake": {}}
    rounds = intake.get("rounds", 0)
    missing = intake_rules.missing(profile)
    if missing and rounds < intake_rules.MAX_ROUNDS:
        return {
            "reply": _text("intake_intro", lang) + "\n" + questions(missing, lang),
            "reply_kind": "question",
            "intake": {"active": True, "rounds": rounds + 1, "profile": profile},
        }
    if "health" in missing:  # never defaulted
        return {"reply": _text("lesson_health_unknown", lang), "reply_kind": "general_mode", "intake": {}}
    profile, defaulted = intake_rules.apply_defaults(profile)
    return {"intake": {}, "lesson": {"profile": profile, "defaulted": defaulted}}


@traced("lesson_planner")
async def lesson_planner(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    lesson, lang = state["lesson"], lang_of(state)
    try:
        if not ctx.lessons:
            raise RuntimeError("practice catalog not loaded")
        pool = safe_pool(ctx.lessons, lesson["profile"]["level"])
        result = await plan_lesson(ctx.llm, lesson["profile"], pool, lang)
    except Exception as exc:  # fail closed: no plan rather than an unchecked one
        return {
            "reply": _text("lesson_plan", lang),
            "reply_kind": "error",
            "errors": node_error(state, "lesson_planner", exc),
        }
    plan = result.plan
    if forbidden_kind(plan.title):  # the only free text from the model
        plan.title = "Yoga dersi" if lang == "tr" else "Yoga class"
    md, citations = render_plan(plan, lesson["profile"], pool, lang, lesson["defaulted"])
    return {
        "reply": md + f"\n\n{_text('lesson_safe_mode', lang)}",
        "reply_kind": "lesson_plan",
        "lesson": {
            **lesson,
            "plan": plan.model_dump(),
            "source": result.source,
            "attempts": result.attempts,
            "violations": result.violations,
            "model": result.model,
            "citations": citations,
        },
    }
