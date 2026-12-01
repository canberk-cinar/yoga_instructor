import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI

from src.config import get_settings
from src.database.session import build_engine, build_sessionmaker
from src.llm.base import Tier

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
    app.state.bridge = None
    if settings.glossary_enabled:
        from src.glossary.bridge import QueryBridge
        from src.repositories import glossary_repo

        async with app.state.sessionmaker() as session:
            terms = await glossary_repo.load_terms(session)
        # An empty table (glossary not loaded yet) simply means no expansion.
        app.state.bridge = QueryBridge(terms) if terms else None
        log.info("Glossary bridge: %d terms", len(terms))
    app.state.llm = None
    if settings.llm_enabled:
        from src.llm.registry import get_llm

        app.state.llm = get_llm(settings)  # no network call here; credentials are checked on first use
        log.info("LLM provider: %s (strong=%s)", app.state.llm.name, app.state.llm.model_for(Tier.strong))
    app.state.agent = None
    stack = AsyncExitStack()
    if app.state.llm is not None:
        from src.agent.graph import AgentContext
        from src.agent.service import ChatAgent, postgres_checkpointer
        from src.privacy.conditions import ConditionCoder
        from src.privacy.repo import load_conditions

        async with app.state.sessionmaker() as session:
            conditions = await load_conditions(session)
        # No conditions loaded -> coder None -> personal health is always blocked (fail-closed).
        coder = ConditionCoder(conditions) if conditions else None
        log.info("Condition coder: %d conditions", len(conditions))
        safety = await _load_safety(app.state.sessionmaker, settings.safety_use_pending_rules)
        lessons = await _load_lessons(app.state.sessionmaker)
        checkpointer = None
        if settings.agent_checkpointer == "postgres":
            checkpointer = await stack.enter_async_context(postgres_checkpointer(settings.database_url))
        app.state.agent = ChatAgent(
            AgentContext(sessionmaker=app.state.sessionmaker, llm=app.state.llm,
                         embedder=app.state.embedder, bridge=app.state.bridge, coder=coder, safety=safety,
                         lessons=lessons),
            checkpointer=checkpointer,
        )
        log.info("Chat agent ready (checkpointer=%s)", settings.agent_checkpointer)
    log.info("Application started (env=%s)", settings.env)
    try:
        yield
    finally:
        await stack.aclose()
        await engine.dispose()
        log.info("Database connections closed")


async def _load_safety(sessionmaker, use_pending: bool):
    """Rules + risk tags for the contraindication engine; None on failure (the graph then
    refuses personal-health answers: fail-closed)."""
    from sqlalchemy import select

    from src.database.models import GlossaryTerm
    from src.safety.repo import load_engine_data, load_risk_tag_seed
    from src.safety.runtime import SafetyData

    try:
        high, _ = load_risk_tag_seed()
        async with sessionmaker() as session:
            rules, tags = await load_engine_data(session)
            names = {t: {"tr": tr, "en": en[0] if en else t} for t, tr, en in (await session.execute(
                select(GlossaryTerm.term_id, GlossaryTerm.tr_name, GlossaryTerm.en_names))).all()}
    except Exception:
        log.exception("Safety data could not be loaded; personal-health answers are disabled")
        return None
    approved = sum(r.review_status == "approved" for r in rules)
    if use_pending:
        log.warning("SAFETY: pending (unreviewed) rules are ACTIVE — development only")
    log.info("Safety engine: %d rules (%d approved), %d tagged terms", len(rules), approved,
             sum(bool(t) for t in tags.values()))
    return SafetyData(rules, tags, high, use_pending=use_pending, names=names)


async def _load_lessons(sessionmaker):
    """Practice catalog for lesson plans; None on failure (no plans: fail-closed)."""
    from src.lessons.catalog import load_catalog, safe_pool

    try:
        async with sessionmaker() as session:
            catalog = await load_catalog(session)
    except Exception:
        log.exception("Practice catalog could not be loaded; lesson plans are disabled")
        return None
    log.info("Lesson catalog: %d practices, safe pool beginner/intermediate/advanced = %d/%d/%d", len(catalog),
             *(len(safe_pool(catalog, lvl)) for lvl in ("beginner", "intermediate", "advanced")))
    return catalog
