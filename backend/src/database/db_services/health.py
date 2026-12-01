"""Readiness probe queries."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def probe(db: AsyncSession) -> tuple[set[str], str | None]:
    """(installed extensions, alembic revision)."""
    installed = {r[0] for r in await db.execute(text("SELECT extname FROM pg_extension"))}
    revision = (await db.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()
    return installed, revision
