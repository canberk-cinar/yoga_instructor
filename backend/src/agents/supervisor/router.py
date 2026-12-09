"""Supervisor: which node runs next. Pure functions of the state (no LLM, no I/O).

Intent classification itself is the intent_router agent (an LLM call with a rule fallback);
these functions only dispatch on what the gate, the router and the other agents wrote.

    gate.input_guard -> emergency | refusal | gate.privacy_gate
    gate.privacy_gate -> referral (red flag) | lesson_planner.profile_intake (lesson / open intake)
                         | general mode (blocked) | intent_router.router
    intent_router.router -> NODE_BY_INTENT, with personal health gated on consent
    qa.evidence_grader -> safety_screener (personal) | answer_generator | retry | abstain
"""

from __future__ import annotations

from collections.abc import Hashable

from langgraph.runtime import Runtime

from src.agents.shared.runtime import AgentContext
from src.agents.state import AgentState

# Typed as LangGraph's path_map type (dict is invariant in its key type).
NODE_BY_INTENT: dict[Hashable, str] = {
    "chitchat": "fallback_responder",
    "out_of_scope": "fallback_responder",
    "lesson_plan": "profile_intake",
    "how_to": "query_planner",
    "anatomy": "query_planner",
    "philosophy": "query_planner",
    "health_effect": "query_planner",
}


def after_guard(state: AgentState) -> str:
    status = state["guard"]["status"]
    if status in ("emergency", "self_harm"):
        return "emergency_responder"
    if status == "injection":
        return "refusal_responder"
    return "privacy_gate"


def after_privacy(state: AgentState, runtime: Runtime[AgentContext]) -> str:
    p = state["privacy"]
    coach = runtime.context.coach
    if p["personal_health"] and p["red_flags"]:
        return "referral_responder"  # local reply, nothing leaves the system, consent or not
    if p["personal_health"] and not coach.personal_health:
        return "general_mode_responder"  # this coach has no condition safety matrix: general advice only
    if not (state.get("user_context") or {}).get("coach_ready", True):
        return "abstain_responder"  # no sources for this coach yet: local reply, no LLM call
    # An open intake takes the answer locally (no router): health answers never reach an LLM.
    if (state.get("intake") or {}).get("active") or state.get("intent") == "lesson_plan":
        return "profile_intake"
    if p["blocked"]:
        return "general_mode_responder"
    return "router" if coach.intent_router else "query_planner"


def after_router(state: AgentState) -> str:
    intent = state["intent"]
    # The LLM saw personal health the keyword rules missed: answer only with consent.
    if intent == "health_effect" and state.get("personal_health_context") and not state["privacy"].get("consented"):
        return "general_mode_responder"
    return NODE_BY_INTENT.get(intent, "query_planner")


def after_intake(state: AgentState) -> str:
    return "lesson_planner" if (state.get("lesson") or {}).get("profile") else "output_guard"


def after_grader(state: AgentState, runtime: Runtime[AgentContext]) -> str:
    if state["sufficiency"]["status"] == "sufficient":
        return "safety_screener" if state["privacy"].get("personal_health") else "answer_generator"
    if state.get("retrieval_attempts", 0) < runtime.context.max_retrieval_attempts:
        return "query_planner"
    return "abstain_responder"


def after_safety(state: AgentState) -> str:
    safety = state["safety"]
    if safety.get("status") != "ok":
        return "output_guard"  # fail-closed reply already set
    if any(d["action"] == "refer" for d in safety["decisions"].values()):
        return "referral_responder"
    return "answer_generator"
