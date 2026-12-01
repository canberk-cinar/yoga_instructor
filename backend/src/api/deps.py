import secrets
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import Settings, get_settings
from src.database.session import session_scope
from src.embeddings.base import EmbeddingProvider
from src.glossary.bridge import QueryBridge
from src.llm.base import LLMProvider


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async for session in session_scope(request.app.state.sessionmaker):
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_embedder(request: Request) -> EmbeddingProvider | None:
    """The model loaded at startup, or None when embeddings are disabled."""
    return getattr(request.app.state, "embedder", None)


EmbedderDep = Annotated[EmbeddingProvider | None, Depends(get_embedder)]


def get_bridge(request: Request) -> QueryBridge | None:
    """Glossary query bridge loaded at startup, or None when disabled/empty."""
    return getattr(request.app.state, "bridge", None)


BridgeDep = Annotated[QueryBridge | None, Depends(get_bridge)]


def get_llm_provider(request: Request) -> LLMProvider | None:
    return getattr(request.app.state, "llm", None)


LLMDep = Annotated[LLMProvider | None, Depends(get_llm_provider)]


def get_agent(request: Request) -> Any:
    """The compiled ChatAgent (src.agent.service), or None when the LLM is disabled."""
    return getattr(request.app.state, "agent", None)


AgentDep = Annotated[Any, Depends(get_agent)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def require_admin(
    settings: SettingsDep,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> None:
    expected = settings.admin_token.get_secret_value()
    if x_admin_token is None or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid admin token")
