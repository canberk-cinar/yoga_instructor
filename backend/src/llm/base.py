"""Provider-independent LLM interface.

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
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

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
class LLMResult(Generic[T]):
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
