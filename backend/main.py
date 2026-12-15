"""App construction: logging, middleware, error handlers, routers, lifespan.

Run: uvicorn main:app --workers 1
(The embedding model is loaded per worker; more workers multiply RAM usage.)

The lifespan is the composition root: it loads the optional components once (embedding
model, glossary bridge, LLM, chat agent) and binds the agent's database ports to
db_services. Every optional component fails soft — off or unavailable means the routes
that need it answer 503, and personal-health / lesson features fail closed.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

import anyio.to_thread
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src import push_dispatch
from src.config import Settings, get_settings
from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import account as account_db
from src.database.db_services import housekeeping as housekeeping_db
from src.observability import RequestContextMiddleware, configure_logging
from src.routes import (
    admin_metrics,
    admin_panel,
    admin_trainers,
    admin_users,
    answers,
    assets,
    auth,
    billing,
    bookings,
    catalog,
    chat,
    chunks,
    classes,
    coaches,
    consent,
    conversations,
    documents,
    exercises,
    feedback,
    gyms,
    health,
    lessons,
    me,
    notifications,
    payments,
    payouts,
    program,
    progress,
    review,
    rooms,
    search,
    shorts,
    today,
    trainer,
    trainers,
    workouts,
)
from src.routes.errors import register_exception_handlers
from src.services import crypto
from src.services.mail import build_mailer
from src.services.payments import PaymentProvider, build_provider
from src.services.push import PushSender, build_push_sender
from src.services.storage import LocalStorage, PrivateStorage
from src.shared.constants import LEVELS

log = logging.getLogger(__name__)


async def _load_bridge():
    from src.database.db_services import glossary as glossary_db
    from src.services.glossary.bridge import QueryBridge

    async with SessionLocal() as db:
        terms = await glossary_db.load_terms(db)
    log.info("Glossary bridge: %d terms", len(terms))
    return QueryBridge(terms) if terms else None  # empty table = no expansion


async def _load_safety(use_pending: bool):
    """None on failure: the graph then refuses personal-health answers (fail-closed)."""
    from src.database.db_services import safety as safety_db
    from src.services.safety.seeds import load_risk_tag_seed

    try:
        high, _ = load_risk_tag_seed()
        async with SessionLocal() as db:
            data = await safety_db.load_safety_data(db, high_risk=high, use_pending=use_pending)
    except Exception:
        log.exception("Safety data could not be loaded; personal-health answers are disabled")
        return None
    if use_pending:
        log.warning("SAFETY: pending (unreviewed) rules are ACTIVE — development only")
    log.info(
        "Safety engine: %d rules (%d approved), %d tagged terms, %d approved warnings",
        len(data.rules),
        sum(r.review_status == "approved" for r in data.rules),
        sum(bool(t) for t in data.practice_tags.values()),
        len(data.warnings),
    )
    return data


async def _load_lessons():
    """None on failure: no lesson plans (fail-closed)."""
    from src.database.db_services import practice as practice_db
    from src.services.lessons.catalog import safe_pool

    try:
        async with SessionLocal() as db:
            catalog = await practice_db.load_catalog(db)
    except Exception:
        log.exception("Practice catalog could not be loaded; lesson plans are disabled")
        return None
    log.info(
        "Lesson catalog: %d practices, safe pools %s",
        len(catalog),
        {lvl: len(safe_pool(catalog, lvl)) for lvl in LEVELS},
    )
    return catalog


async def _load_semantic(app: FastAPI, settings: Settings):
    """None without the embedding model or on a failure: the keyword rules still run."""
    if app.state.embedder is None:
        log.warning("SAFETY: no embedding model, the similarity guard is off (keyword rules only)")
        return None
    from src.services.safety.semantic import build_guard

    try:
        return await anyio.to_thread.run_sync(build_guard, app.state.embedder, settings.storage_dir / "cache")
    except Exception:
        log.exception("Similarity guard could not be built; keyword rules only")
        return None


async def _housekeeping_loop(interval_hours: float, storage: PrivateStorage, app: FastAPI) -> None:
    """Cleanup now, then every `interval_hours`, until cancelled at shutdown."""
    while True:
        await housekeeping_db.run_once(storage)
        try:
            await account_db.purge_archived(app.state.agent, storage)
        except Exception:
            log.exception("Archived account purge failed")
        await anyio.sleep(interval_hours * 3600)


async def _lifecycle_loop(interval_minutes: float, provider: PaymentProvider) -> None:
    """Lessons, classes and refunds every few minutes (their rules are measured in hours)."""
    while True:
        await housekeeping_db.run_lifecycle(provider)
        await anyio.sleep(interval_minutes * 60)


async def _shorts_loop(interval_seconds: float, storage: PrivateStorage, workdir: Path) -> None:
    """Shorts video jobs: analyse uploads, render clips (ffmpeg in a thread, one at a time)."""
    from src.database.db_services import shorts as shorts_db

    await shorts_db.reset_in_flight()
    while True:
        try:
            await shorts_db.run_once(storage, workdir)
        except Exception:
            log.exception("Shorts job failed")
        await anyio.sleep(interval_seconds)


async def _push_loop(interval_seconds: float, sender: PushSender) -> None:
    """New notifications go to the phones within a few seconds."""
    while True:
        try:
            await push_dispatch.run_once(sender)
        except Exception:
            log.exception("Push job failed")
        await anyio.sleep(interval_seconds)


async def _stop_task(task: asyncio.Task) -> None:
    task.cancel()
    await asyncio.gather(
        task, return_exceptions=True
    )  # let an in-flight purge finish unwinding before the engine closes


async def _build_agent(app: FastAPI, settings: Settings, stack: AsyncExitStack):
    # LangGraph is imported only here (~0.7 s): not at all when the LLM is off.
    from src.agents.graph import ChatAgent
    from src.agents.shared.checkpointer import postgres_checkpointer
    from src.agents.shared.runtime import AgentContext
    from src.composition import agent_ports
    from src.database.db_services import condition as condition_db
    from src.services.privacy.conditions import ConditionCoder

    async with SessionLocal() as db:
        conditions = await condition_db.load_conditions(db)
    coder = ConditionCoder(conditions) if conditions else None  # None: personal health always blocked
    log.info("Condition coder: %d conditions", len(conditions))
    checkpointer = None
    if settings.agent_checkpointer == "postgres":
        checkpointer = await stack.enter_async_context(postgres_checkpointer(settings.database_url))
    ctx = AgentContext(
        **agent_ports(app.state.embedder),
        llm=app.state.llm,
        embedder=app.state.embedder,
        bridge=app.state.bridge,
        coder=coder,
        safety=await _load_safety(settings.safety_use_pending_rules),
        lessons=await _load_lessons(),
        semantic=await _load_semantic(app, settings),
    )
    log.info("Chat agent ready (checkpointer=%s)", settings.agent_checkpointer)
    return ChatAgent(ctx, checkpointer=checkpointer)


async def _sync_lesson_library() -> None:
    """The ready-made lesson library follows its generator (seeds/lesson_library.yaml); review status is kept.
    A failure is logged, not fatal: the rest of the app works without the library."""
    from src.database.db_services import lessons as lessons_db
    from src.services.training.lesson_library import library

    try:
        async with SessionLocal() as db:
            n = await lessons_db.sync_library(db, library())
        log.info("Lesson library synced: %d lessons", n)
    except Exception:
        log.exception("Lesson library sync failed")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.embedder = app.state.bridge = app.state.llm = app.state.agent = None
    app.state.mailer = build_mailer(settings)
    app.state.push = build_push_sender(settings)  # None = push off
    app.state.storage = LocalStorage(settings.private_storage_dir)
    crypto.check_ready()  # prod refuses to start without the document key
    app.state.payments = build_provider(settings)  # prod refuses the fake provider
    stack = AsyncExitStack()
    try:
        await _sync_lesson_library()
        if settings.embedding_enabled:
            # Loaded ONCE per process (~1.2 GB in bfloat16): run uvicorn with --workers 1.
            from src.services.embedding.registry import get_provider

            app.state.embedder = await anyio.to_thread.run_sync(get_provider, settings)
            log.info("Embedding model ready: %s", app.state.embedder.model_tag)
        if settings.glossary_enabled:
            app.state.bridge = await _load_bridge()
        if settings.llm_enabled:
            from src.agents.shared.llm_client import Tier, get_llm

            app.state.llm = get_llm(settings)  # no network call here; credentials are checked on first use
            log.info("LLM provider: %s (strong=%s)", app.state.llm.name, app.state.llm.model_for(Tier.strong))
            app.state.agent = await _build_agent(app, settings, stack)
        if settings.background_jobs:
            housekeeping = asyncio.create_task(
                _housekeeping_loop(settings.housekeeping_interval_hours, app.state.storage, app)
            )
            stack.push_async_callback(_stop_task, housekeeping)
            lifecycle = asyncio.create_task(_lifecycle_loop(settings.lifecycle_interval_minutes, app.state.payments))
            stack.push_async_callback(_stop_task, lifecycle)
            shorts_jobs = asyncio.create_task(
                _shorts_loop(
                    settings.shorts_interval_seconds, app.state.storage, settings.storage_dir / "tmp" / "render"
                )
            )
            stack.push_async_callback(_stop_task, shorts_jobs)
            if app.state.push is not None:
                push_jobs = asyncio.create_task(_push_loop(settings.push_interval_seconds, app.state.push))
                stack.push_async_callback(_stop_task, push_jobs)
        log.info("Application started", extra={"env": settings.env})
        yield
    finally:
        await stack.aclose()
        await dispose_engine()
        log.info("Database connections closed")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json_logs=settings.log_json)
    app = FastAPI(title="Yoga Instructor", version="0.1.0", lifespan=lifespan)
    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    if settings.cors_origins:
        if "*" in settings.cors_origins:
            raise ValueError("YOGA_CORS_ORIGINS must list exact origins, not '*' (credentials are allowed)")
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Auth-Transport"],
            expose_headers=["X-Request-ID", "Retry-After"],
            max_age=600,
        )
    for r in (
        health,
        auth,
        me,
        documents,
        chunks,
        assets,
        search,
        answers,
        billing,
        catalog,
        chat,
        coaches,
        consent,
        review,
        admin_users,
        admin_metrics,
        feedback,
        notifications,
        trainer,
        trainers,
        gyms,
        bookings,
        classes,
        rooms,
        payments,
        payouts,
        lessons,
        shorts,
        conversations,
        admin_trainers,
        admin_panel,
        exercises,
        program,
        progress,
        today,
        workouts,
    ):
        app.include_router(r.router)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, workers=1)
