"""LLM client: the provider-independent interface every agent uses, and `get_llm`.

Concrete providers live next to it (anthropic_client.py, fake_llm.py) and are imported
lazily by `get_llm`, so importing this module does not load the Anthropic SDK.

Provider-independent LLM interface.

Two tiers, as in ../../plan.md V1:
    fast    routing, classification, query rewriting (cheap, low latency)
    strong  answers, lesson plans, verification

Callers ask for a tier and a Pydantic schema; the provider returns a validated
object. Which model backs a tier, retries, fallbacks and caching are the
provider's business.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, TypeVar

from pydantic import BaseModel

from src.config import Settings

T = TypeVar("T", bound=BaseModel)


class Tier(StrEnum):
    fast = "fast"
    strong = "strong"


@dataclass(slots=True, frozen=True)
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass(slots=True)
class LLMResult[T: BaseModel]:
    parsed: T
    model: str  # the model that actually answered (may be a fallback)
    usage: LLMUsage = field(default_factory=LLMUsage)
    request_id: str | None = None
    fallback_used: bool = False


class LLMError(Exception):
    """Base class; carries a short, log-safe reason."""


class LLMUnavailableError(LLMError):
    """Transient: rate limit, overload, timeout, network — after retries and fallbacks."""


class LLMConfigError(LLMError):
    """Permanent until fixed: missing/invalid credentials, unknown model."""


class LLMRefusalError(LLMError):
    """The model declined (stop_reason "refusal"), fallbacks included."""

    def __init__(self, message: str, category: str | None = None) -> None:
        super().__init__(message)
        self.category = category


class LLMOutputError(LLMError):
    """The response could not be parsed into the requested schema (e.g. cut off by max_tokens)."""


class LLMProvider(Protocol):
    name: str

    def model_for(self, tier: Tier) -> str: ...

    async def generate_structured(
        self,
        *,
        tier: Tier,
        system: str,
        user: str,
        schema: type[T],
        max_tokens: int = 16000,
    ) -> LLMResult[T]: ...


def get_llm(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "fake":
        from src.agents.shared.fake_llm import FakeLLMProvider

        return FakeLLMProvider()
    if settings.llm_provider == "anthropic":
        from src.agents.shared.anthropic_client import AnthropicProvider

        key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        return AnthropicProvider(
            strong_model=settings.llm_strong_model,
            fast_model=settings.llm_fast_model,
            fallback_model=settings.llm_fallback_model,
            timeout_s=settings.llm_timeout_s,
            max_retries=settings.llm_max_retries,
            api_key=key,
        )
    raise ValueError(f"Unknown LLM provider {settings.llm_provider!r}")
