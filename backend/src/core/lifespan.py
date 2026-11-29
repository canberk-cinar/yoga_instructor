import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.config import get_settings
from src.database.session import build_engine, build_sessionmaker

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = build_engine(settings)
    app.state.engine = engine
    app.state.sessionmaker = build_sessionmaker(engine)

    # Embedding phase: if settings.embedding_enabled, the model is loaded ONCE here
    # and stored on app.state.embedder (run uvicorn with --workers 1).
    log.info("Application started (env=%s)", settings.env)
    try:
        yield
    finally:
        await engine.dispose()
        log.info("Database connections closed")
