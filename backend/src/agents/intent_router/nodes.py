"""Intent router (fast tier): intent + whether the user describes their own health.

Only decides the branch; never answers. Sees the outbound (masked / coded) message and the
last two exchanges of history. On any LLM error it falls back to the deterministic rule
router (§2.7). chitchat and out-of-scope messages end here with a fixed reply.
"""

from __future__ import annotations

from html import escape
from typing import Any

from langgraph.runtime import Runtime

from src.agents.shared.llm_client import LLMError, LLMProvider, Tier
from src.agents.shared.prompt_loader import get_agent_dir, load_prompts
from src.agents.shared.rules import rule_route
from src.agents.shared.runtime import AgentContext, lang_of, node_error, traced
from src.agents.shared.schemas import RouteDecision
from src.agents.state import AgentState

_AGENT_DIR = get_agent_dir(__file__)
HISTORY_MESSAGES = 4  # last two exchanges are enough for follow-ups ("peki kobra?")


def build_router_message(message: str, history: list[dict[str, str]] | None = None) -> str:
    turns = (history or [])[-HISTORY_MESSAGES:]
    hist = "\n".join(f"{t['role']}: {escape(t['content'][:300])}" for t in turns)
    return f"<history>\n{hist}\n</history>\n\n<message>\n{escape(message)}\n</message>"


async def route_with_llm(llm: LLMProvider, message: str, history: list[dict[str, str]] | None = None) -> RouteDecision:
    result = await llm.generate_structured(
        tier=Tier.fast,
        system=load_prompts(_AGENT_DIR)["system_prompt"],
        user=build_router_message(message, history),
        schema=RouteDecision,
        max_tokens=1024,
    )
    return result.parsed


@traced("router")
async def router(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        d = await route_with_llm(ctx.llm, state["outbound_message"], state.get("messages"))
        # `language` stays from input_guard (raw message, local): the router only sees the outbound form.
        return {"intent": d.intent, "personal_health_context": d.personal_health_context, "route_source": "llm"}
    except LLMError as exc:
        intent, personal = rule_route(state["outbound_message"], ctx.bridge)
        return {
            "intent": intent,
            "personal_health_context": personal,
            "route_source": "rules",
            "errors": node_error(state, "router", exc),
        }


@traced("fallback_responder")
async def fallback_responder(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    key = "chitchat" if state["intent"] == "chitchat" else "out_of_scope"
    return {"reply": load_prompts(_AGENT_DIR, lang_of(state))[key], "reply_kind": "fallback"}
