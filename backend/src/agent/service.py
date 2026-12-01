"""A compiled chat agent: graph + checkpointer + runtime context.

Built once at startup (src/core/lifespan.py) when the LLM is enabled. Importing this
module pulls in LangGraph (~0.7 s), so the API layer only references it lazily.

Checkpointer
- "postgres" (default): AsyncPostgresSaver on a psycopg pool; threads survive restarts.
  Its tables are created by `setup()` and versioned by LangGraph, not Alembic
  (migrations/env.py excludes them).
- "memory": InMemorySaver, for tests and quick runs.
"""

from __future__ import annotations

import contextlib
import dataclasses
from collections.abc import AsyncIterator
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from src.agent.graph import RECURSION_LIMIT, AgentContext, build_graph
from src.agent.state import AgentState, turn_input


class ChatAgent:
    def __init__(self, ctx: AgentContext, checkpointer: Any | None = None) -> None:
        self.ctx = ctx
        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = build_graph().compile(checkpointer=self.checkpointer)

    async def run(self, message: str, thread_id: str, user_id: str | None = None) -> AgentState:
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
        # The raw message travels in a per-turn copy of the context, not in the (persisted) state.
        ctx = dataclasses.replace(self.ctx, message=message)
        return await self.graph.ainvoke(turn_input(user_id), config, context=ctx)

    async def delete_thread(self, thread_id: str) -> None:
        await self.checkpointer.adelete_thread(thread_id)


def libpq_url(database_url: str) -> str:
    """postgresql+asyncpg://... (SQLAlchemy) -> postgresql://... (libpq / psycopg)."""
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


@contextlib.asynccontextmanager
async def postgres_checkpointer(database_url: str, max_size: int = 4) -> AsyncIterator[Any]:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    # autocommit + dict_row + no prepared statements: required by AsyncPostgresSaver.
    pool = AsyncConnectionPool(
        libpq_url(database_url), min_size=1, max_size=max_size, open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    await pool.open()
    try:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()  # idempotent; creates/upgrades the checkpoint tables
        yield saver
    finally:
        await pool.close()
