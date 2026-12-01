"""Composition helper: bind the agent's database port to db_services.

The agent never imports db_services (agents don't touch the DB); main.py, the eval scripts
and the tests compose it through these functions instead.
"""

from __future__ import annotations

import functools

from src.database.db_services import search as search_db
from src.services.embedding.base import EmbeddingProvider


def agent_ports(embedder: EmbeddingProvider | None) -> dict:
    """Keyword arguments for AgentContext: retrieve(queries, mode=, top_k=)."""
    return {"retrieve": functools.partial(search_db.retrieve_for_agent, embedder=embedder)}
