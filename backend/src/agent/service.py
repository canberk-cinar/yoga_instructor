"""A compiled chat agent: graph + checkpointer + runtime context.

Built once at startup (src/core/lifespan.py) when the LLM is enabled. Importing this
module pulls in LangGraph (~0.7 s), so the API layer only references it lazily.

Checkpointer: in-process `InMemorySaver` — threads live as long as the process and
need a single worker. A Postgres checkpointer comes with long-term memory.
"""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from src.agent.graph import RECURSION_LIMIT, AgentContext, build_graph
from src.agent.state import AgentState, turn_input


class ChatAgent:
    def __init__(self, ctx: AgentContext, checkpointer: Any | None = None) -> None:
        self.ctx = ctx
        self.graph = build_graph().compile(checkpointer=checkpointer or InMemorySaver())

    async def run(self, message: str, thread_id: str) -> AgentState:
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
        return await self.graph.ainvoke(turn_input(message), config, context=self.ctx)
