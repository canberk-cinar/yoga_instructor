"""Anthropic (Claude) implementation of LLMProvider.

- Async client; per-request timeout; the SDK retries 408/409/429/5xx/connection
  errors with exponential backoff (`max_retries`).
- After the SDK gives up on a transient error, the call is retried once on a
  secondary model (`fallback_model`) — "ikincil model" in ../../plan.md §2.7.
- Strong tier (Claude Opus 5.5): server-side refusal fallback is on
  (`fallbacks="default"`, beta header) so a policy decline is re-run on a suitable
  model inside the same call. Claude Haiku 5.5 has no server-side fallback, so the
  fast tier does not send it.
- The system prompt is sent as one block with `cache_control`: it is identical on
  every request, so after the first call it is read from the prompt cache. The
  per-question sources go in the user message, after the cached prefix.
- Structured output via `messages.parse(output_format=<Pydantic model>)`; thinking
  and effort are left at the model defaults (Opus 5.5: adaptive, effort medium).
"""

from __future__ import annotations

import logging

import anthropic

from src.agents.shared.llm_client import (
    LLMConfigError,
    LLMOutputError,
    LLMRefusalError,
    LLMResult,
    LLMUnavailableError,
    LLMUsage,
    T,
    Tier,
)

log = logging.getLogger(__name__)

REFUSAL_FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept the server-side `fallbacks` parameter (Haiku 5.5 does not).
SERVER_FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-opus-5",
}


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        *,
        strong_model: str,
        fast_model: str,
        fallback_model: str | None,
        timeout_s: float,
        max_retries: int,
        api_key: str | None = None,
        client: anthropic.AsyncAnthropic | None = None,
    ) -> None:
        self._models = {Tier.strong: strong_model, Tier.fast: fast_model}
        self._fallback_model = fallback_model
        # api_key=None: the SDK resolves ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN or an `ant auth` profile.
        self._client = client or anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout_s, max_retries=max_retries)

    def model_for(self, tier: Tier) -> str:
        return self._models[tier]

    async def generate_structured(
        self,
        *,
        tier: Tier,
        system: str,
        user: str,
        schema: type[T],
        max_tokens: int = 16000,
    ) -> LLMResult[T]:
        model = self.model_for(tier)
        try:
            return await self._call(model, system, user, schema, max_tokens)
        except LLMUnavailableError:
            if not self._fallback_model or self._fallback_model == model:
                raise
            log.warning("LLM %s unavailable after retries; trying fallback %s", model, self._fallback_model)
            result = await self._call(self._fallback_model, system, user, schema, max_tokens)
            result.fallback_used = True
            return result

    async def _call(self, model: str, system: str, user: str, schema: type[T], max_tokens: int) -> LLMResult[T]:
        kwargs: dict = {}
        if model in SERVER_FALLBACK_MODELS:
            kwargs = {"betas": [REFUSAL_FALLBACK_BETA], "fallbacks": "default"}
        try:
            response = await self._client.beta.messages.parse(
                model=model,
                max_tokens=max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                output_format=schema,
                **kwargs,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError, anthropic.NotFoundError) as exc:
            raise LLMConfigError(f"{type(exc).__name__}: check the API key and model id ({model})") from exc
        except (anthropic.RateLimitError, anthropic.APITimeoutError, anthropic.APIConnectionError) as exc:
            raise LLMUnavailableError(type(exc).__name__) from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                raise LLMUnavailableError(f"HTTP {exc.status_code}") from exc
            raise  # other 4xx: a bug in our request, surface it

        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise LLMRefusalError("model declined", getattr(details, "category", None))
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise LLMOutputError(f"no valid structured output (stop_reason={response.stop_reason})")

        u = response.usage
        return LLMResult(
            parsed=response.parsed_output,
            model=response.model,
            usage=LLMUsage(
                input_tokens=u.input_tokens or 0,
                output_tokens=u.output_tokens or 0,
                cache_read_input_tokens=u.cache_read_input_tokens or 0,
                cache_creation_input_tokens=u.cache_creation_input_tokens or 0,
            ),
            request_id=getattr(response, "_request_id", None),
        )
