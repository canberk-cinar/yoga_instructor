import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio.to_thread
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

    # The embedding model is loaded ONCE per process (~1.2 GB in bfloat16).
    # Run uvicorn with --workers 1: every worker would load its own copy.
    app.state.embedder = None
    if settings.embedding_enabled:
        from src.embeddings.registry import get_provider

        app.state.embedder = await anyio.to_thread.run_sync(get_provider, settings)
        log.info("Embedding model ready: %s", app.state.embedder.model_tag)
    log.info("Application started (env=%s)", settings.env)
    try:
        yield
    finally:
        await engine.dispose()
        log.info("Database connections closed")
