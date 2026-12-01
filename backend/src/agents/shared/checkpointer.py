"""Postgres checkpointer for chat threads (AsyncPostgresSaver on a psycopg pool).

Threads survive restarts. Its tables are created by `setup()` and versioned by LangGraph,
not Alembic (migrations/env.py excludes them). Tests and quick runs use InMemorySaver.
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from typing import Any


def libpq_url(database_url: str) -> str:
    """postgresql+asyncpg://... (SQLAlchemy) -> postgresql://... (libpq / psycopg)."""
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


@contextlib.asynccontextmanager
async def postgres_checkpointer(database_url: str, max_size: int = 4) -> AsyncIterator[Any]:
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    # autocommit + dict_row + no prepared statements: required by AsyncPostgresSaver.
    pool: AsyncConnectionPool = AsyncConnectionPool(
        libpq_url(database_url),
        min_size=1,
        max_size=max_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    await pool.open()
    try:
        saver = AsyncPostgresSaver(pool)  # type: ignore[arg-type]  # row_factory=dict_row is set via kwargs above
        await saver.setup()  # idempotent; creates/upgrades the checkpoint tables
        yield saver
    finally:
        await pool.close()
