"""Builds the chat graph from the sub-agents and runs it with a checkpointer.

    gate            input_guard, privacy_gate, emergency / refusal / general mode / referral replies
    intent_router   router (LLM, rule fallback), fallback_responder
    qa              query_planner, retriever, evidence_grader, answer_generator
    safety_screener safety_screener
    lesson_planner  profile_intake, lesson_planner
    composer        abstain_responder, output_guard (-> `result`), memory_writer
    supervisor      the conditional edges (supervisor/router.py)

The route loads what the agents need from the DB (state["user_context"]); the only DB access
inside the graph is the retrieval port of the runtime context (corrective retry loop).
"""

from __future__ import annotations

import dataclasses
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from src.agents.composer.nodes import abstain_responder, memory_writer, output_guard
from src.agents.gate.nodes import (
    emergency_responder,
    general_mode_responder,
    input_guard,
    privacy_gate,
    referral_responder,
    refusal_responder,
)
from src.agents.intent_router.nodes import fallback_responder, router
from src.agents.lesson_planner.nodes import lesson_planner, profile_intake
from src.agents.qa.nodes import answer_generator, evidence_grader, query_planner, retriever
from src.agents.safety_screener.nodes import safety_screener
from src.agents.shared.runtime import AgentContext
from src.agents.state import AgentState, turn_input
from src.agents.supervisor.router import (
    after_grader,
    after_guard,
    after_intake,
    after_privacy,
    after_router,
    after_safety,
)
from src.shared.coaches import Coach

RECURSION_LIMIT = 25  # safety net against unexpected loops (the retry loop is capped at 2)
NODES = (
    input_guard, privacy_gate, emergency_responder, refusal_responder, general_mode_responder, referral_responder,
    router, fallback_responder,
    query_planner, retriever, evidence_grader, answer_generator,
    safety_screener,
    profile_intake, lesson_planner,
    abstain_responder, output_guard, memory_writer,
)  # fmt: skip
TO_COMPOSER = (
    "emergency_responder", "refusal_responder", "fallback_responder", "general_mode_responder",
    "referral_responder", "abstain_responder", "answer_generator", "lesson_planner",
)  # fmt: skip


def build_graph() -> StateGraph[AgentState, AgentContext, AgentState, AgentState]:
    g = StateGraph(AgentState, context_schema=AgentContext)
    for fn in NODES:
        g.add_node(fn.__name__, fn)  # type: ignore[call-overload]  # traced() erases the runtime param name LangGraph's overloads match on
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", after_guard, ["emergency_responder", "refusal_responder", "privacy_gate"])
    g.add_conditional_edges(
        "privacy_gate",
        after_privacy,
        [
            "referral_responder",
            "profile_intake",
            "general_mode_responder",
            "abstain_responder",
            "router",
            "query_planner",
        ],
    )
    g.add_conditional_edges(
        "router", after_router, ["fallback_responder", "profile_intake", "general_mode_responder", "query_planner"]
    )
    g.add_conditional_edges("profile_intake", after_intake, ["lesson_planner", "output_guard"])
    g.add_edge("query_planner", "retriever")
    g.add_edge("retriever", "evidence_grader")
    g.add_conditional_edges(
        "evidence_grader", after_grader, ["safety_screener", "answer_generator", "query_planner", "abstain_responder"]
    )
    g.add_conditional_edges("safety_screener", after_safety, ["referral_responder", "answer_generator", "output_guard"])
    for n in TO_COMPOSER:
        g.add_edge(n, "output_guard")
    g.add_edge("output_guard", "memory_writer")
    g.add_edge("memory_writer", END)
    return g


class ChatAgent:
    """The compiled graph with its checkpointer (one per app, built in main.py's lifespan).

    Importing this module pulls in LangGraph (~0.7 s): only when the LLM is enabled."""

    def __init__(self, ctx: AgentContext, checkpointer: Any | None = None) -> None:
        self.ctx = ctx
        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = build_graph().compile(checkpointer=self.checkpointer)

    async def run(
        self,
        message: str,
        thread_id: str,
        user_id: str | None = None,
        user_context: dict | None = None,
        coach: Coach | None = None,
    ) -> AgentState:
        config: RunnableConfig = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
        # The raw message travels in a per-turn copy of the context, not in the (persisted) state.
        ctx = dataclasses.replace(self.ctx, message=message, coach=coach or self.ctx.coach)
        return cast(AgentState, await self.graph.ainvoke(turn_input(user_id, user_context), config, context=ctx))

    async def history(self, thread_id: str) -> list[dict[str, str]]:
        """The stored turns of a thread: user lines are the masked text the LLM saw (or "[redacted]"
        for emergency / referral / general-mode turns), assistant lines are the replies."""
        config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
        snapshot = await self.graph.aget_state(config)
        return list((snapshot.values or {}).get("messages", []))

    async def delete_thread(self, thread_id: str) -> None:
        await self.checkpointer.adelete_thread(thread_id)
