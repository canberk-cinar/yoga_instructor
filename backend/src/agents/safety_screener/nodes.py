"""Safety screener: contraindication screening for consented personal-health questions.

Screens the poses the question names (glossary match on the outbound text) against the
user's coded conditions with the deterministic engine (services/safety/engine.py). A
`refer` decision ends the turn with a referral; any failure or missing data is fail-closed
(fixed reply, no answer call). The decisions are shown to the user by composer.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from src.agents.shared.prompt_loader import get_agent_dir, load_prompts
from src.agents.shared.runtime import AgentContext, lang_of, node_error, traced
from src.agents.state import AgentState

_AGENT_DIR = get_agent_dir(__file__)


@traced("safety_screener")
async def safety_screener(state: AgentState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
    ctx = runtime.context
    try:
        if ctx.safety is None:
            raise RuntimeError("safety data not loaded")
        matches = ctx.bridge.match(state["outbound_message"]) if ctx.bridge else []
        poses = [m.term.term_id for m in matches if m.term.category == "asana"]
        result = ctx.safety.screen(state["privacy"]["conditions"], poses)
    except Exception as exc:
        return {
            "safety": {"status": "error"},
            "reply": load_prompts(_AGENT_DIR, lang_of(state))["safety_unavailable"],
            "reply_kind": "error",
            "errors": node_error(state, "safety_screener", exc),
        }
    return {"safety": {"status": "ok", "practices": poses, **result.to_dict()}}
