"""Composition helpers: bind the agent's database port to db_services, and refresh the data
the running agent holds (safety rules and warnings) after a review decision.

The agent never imports db_services (agents don't touch the DB); main.py, the eval scripts
and the tests compose it through these functions instead.
"""

from __future__ import annotations

import dataclasses
import functools
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db_services import safety as safety_db
from src.database.db_services import search as search_db
from src.services.embedding.base import EmbeddingProvider
from src.services.safety.seeds import load_risk_tag_seed

log = logging.getLogger(__name__)


def agent_ports(embedder: EmbeddingProvider | None) -> dict:
    """Keyword arguments for AgentContext: retrieve(queries, mode=, top_k=)."""
    return {"retrieve": functools.partial(search_db.retrieve_for_agent, embedder=embedder)}


async def reload_safety(agent: Any, db: AsyncSession, *, use_pending: bool) -> bool:
    """Swap the running agent's safety data for a fresh read (after a review decision), so the
    decision applies from the next chat turn without a restart. On a failure the agent gets
    no safety data at all: personal health questions are then refused (fail-closed) rather than
    answered with rules or warning texts that a reviewer may just have rejected."""
    if agent is None:
        return False
    try:
        high = agent.ctx.safety.high_risk if agent.ctx.safety else load_risk_tag_seed()[0]
        data = await safety_db.load_safety_data(db, high_risk=high, use_pending=use_pending)
    except Exception:
        log.exception("Safety reload failed; personal-health answers are disabled until it succeeds")
        agent.ctx = dataclasses.replace(agent.ctx, safety=None)
        return False
    agent.ctx = dataclasses.replace(agent.ctx, safety=data)  # one attribute swap: turns see old or new
    return True
