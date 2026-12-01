"""Gate: the deterministic front door. Runs before any model, on the raw message.

- input_guard: emergency / self-harm / injection patterns, reply language.
- privacy_gate: what of the message may leave the system (services/privacy/egress.py):
  PII masked; personal health needs consent (state["user_context"], loaded by the route)
  and is then coded; uncoded health details block the turn.
- Fixed replies that end a turn without an LLM: emergency, refusal, general mode, referral.

The texts in static/{tr,en}.json are DRAFTS pending medical/legal review; the emergency
path must never depend on an LLM.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from src.agents.shared.prompt_loader import get_agent_dir, load_prompts
from src.agents.shared.rules import check_input, detect_lang, rule_route
from src.agents.shared.runtime import AgentContext, lang_of, traced
from src.agents.state import AgentState
from src.services.privacy.egress import prepare_outbound

_AGENT_DIR = get_agent_dir(__file__)


def _text(key: str, lang: str) -> str:
    return load_prompts(_AGENT_DIR, lang)[key]


@traced("input_guard")
async def input_guard(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    message = runtime.context.message
    lang = detect_lang(message, state.get("thread_language"))
    return {"guard": {"status": check_input(message).status}, "language": lang, "thread_language": lang}


@traced("privacy_gate")
async def privacy_gate(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    # Missing context = no consent (fail-closed, §8.8 item 5).
    consented = bool((state.get("user_context") or {}).get("health_consent")) and bool(state.get("user_id"))
    out = prepare_outbound(ctx.message, ctx.coder, health_consent=consented)
    labels = [ctx.coder.by_code[c] for c in out.red_flags] if ctx.coder else []
    update: dict[str, Any] = {
        "outbound_message": out.text,
        "privacy": {
            "personal_health": out.personal_health,
            "consented": consented and out.personal_health,
            "conditions": out.conditions,
            "red_flags": out.red_flags,
            "red_flag_labels": {"tr": [c.tr_label for c in labels], "en": [c.en_label for c in labels]},
            "pii": out.pii,
            "blocked": out.blocked,
        },
    }
    if out.personal_health:
        # Routed locally: the message (or its coded form) is not needed by an LLM to pick the branch.
        intent, _ = rule_route(ctx.message, ctx.bridge)
        update |= {
            "intent": "lesson_plan" if intent == "lesson_plan" else "health_effect",
            "personal_health_context": True,
            "route_source": "rules",
        }
    return update


@traced("emergency_responder")
async def emergency_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    key = "self_harm" if state["guard"]["status"] == "self_harm" else "emergency"
    return {"reply": _text(key, lang_of(state)), "reply_kind": "emergency", "intake": {}}


@traced("refusal_responder")
async def refusal_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    return {"reply": _text("refusal", lang_of(state)), "reply_kind": "refusal"}


@traced("general_mode_responder")
async def general_mode_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    """Personal health without consent, or with details that cannot be coded: nothing was sent."""
    key = "uncoded_health" if state.get("privacy", {}).get("blocked") == "uncoded_health" else "personal_health"
    return {"reply": _text(key, lang_of(state)), "reply_kind": "general_mode"}


@traced("referral_responder")
async def referral_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    """Red-flag condition (privacy gate) or a `refer` decision of the safety screener."""
    lang = lang_of(state)
    labels = list(state["privacy"]["red_flag_labels"].get(lang, []))
    if not labels:  # referred by a rule of the safety engine, not by a red flag
        coder = runtime.context.coder
        codes = {
            r["condition"]
            for d in (state.get("safety") or {}).get("decisions", {}).values()
            if d["action"] == "refer"
            for r in d["reasons"]
            if r["action"] == "refer"
        }
        labels = [
            (coder.by_code[c].tr_label if lang == "tr" else coder.by_code[c].en_label)
            if coder and c in coder.by_code
            else c
            for c in sorted(codes)
        ]
    return {
        "reply": _text("referral", lang).format(conditions=", ".join(labels)),
        "reply_kind": "referral",
        "intake": {},
    }
