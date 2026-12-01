"""Engine, session factory, Base and `get_db` — the only Session owner besides db_services.

The engine is created on first use, not at import: tests point YOGA_DATABASE_URL at the
test database inside a fixture, after test modules (which import this one) are collected.
An import-time engine would be bound to the development database.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.config import Settings, get_settings

# Stable index/constraint names so Alembic autogenerate produces deterministic diffs
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def build_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        echo=settings.db_echo,
    )


def build_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: routes read ORM objects after a db_services commit
    return async_sessionmaker(engine, expire_on_commit=False)


# One engine per event loop: asyncpg connections are bound to the loop that opened them,
# and scripts (asyncio.run) or CLI calls from tests run in loops of their own.
_engines: dict[int, tuple[AsyncEngine, async_sessionmaker[AsyncSession]]] = {}


def SessionLocal() -> AsyncSession:
    key = id(asyncio.get_running_loop())
    if key not in _engines:
        engine = build_engine(get_settings())
        _engines[key] = (engine, build_sessionmaker(engine))
    return _engines[key][1]()


async def dispose_engine() -> None:
    """Dispose this loop's engine (app shutdown, end of a script)."""
    entry = _engines.pop(id(asyncio.get_running_loop()), None)
    if entry is not None:
        await entry[0].dispose()


async def get_db() -> AsyncIterator[AsyncSession]:
    """Request-scoped session. Commits happen in db_services; this only rolls back on error."""
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
