"""Settings -> LLM provider. The only place that knows the concrete classes."""

from __future__ import annotations

from src.config import Settings
from src.llm.base import LLMProvider


def get_llm(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "fake":
        from src.llm.fake import FakeLLMProvider

        return FakeLLMProvider()
    if settings.llm_provider == "anthropic":
        from src.llm.anthropic_provider import AnthropicProvider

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
