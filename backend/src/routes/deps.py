"""Route-level dependencies: the request session and the components loaded at startup.

Routes only pass `db` through to db_services; they never call methods on it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.agents.shared.llm_client import LLMProvider
from src.config import Settings, get_settings
from src.database.db import get_db
from src.services.embedding.base import EmbeddingProvider
from src.services.glossary.bridge import QueryBridge

if TYPE_CHECKING:  # importing the agent pulls in LangGraph (~0.7 s): only when the LLM is on
    from src.agents.graph import ChatAgent

DbDep = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_embedder(request: Request) -> EmbeddingProvider | None:
    return getattr(request.app.state, "embedder", None)


def get_bridge(request: Request) -> QueryBridge | None:
    return getattr(request.app.state, "bridge", None)


def get_llm(request: Request) -> LLMProvider | None:
    return getattr(request.app.state, "llm", None)


def get_agent(request: Request) -> ChatAgent | None:
    return getattr(request.app.state, "agent", None)


EmbedderDep = Annotated[EmbeddingProvider | None, Depends(get_embedder)]
BridgeDep = Annotated[QueryBridge | None, Depends(get_bridge)]
LLMDep = Annotated[LLMProvider | None, Depends(get_llm)]
AgentDep = Annotated["ChatAgent | None", Depends(get_agent)]
