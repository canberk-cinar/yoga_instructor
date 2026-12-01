from fastapi import FastAPI

from src.config import get_settings
from src.core.errors import register_exception_handlers
from src.core.lifespan import lifespan
from src.core.logging import configure_logging
from src.api.routers import catalog, chat, health

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Yoga Instructor", version="0.1.0", lifespan=lifespan)
    register_exception_handlers(app)

    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(catalog.router, prefix=API_PREFIX)  # admin-only read API + search
    app.include_router(chat.router, prefix=API_PREFIX)  # admin-only agent chat
    return app
