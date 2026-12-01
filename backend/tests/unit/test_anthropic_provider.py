"""AnthropicProvider against a stubbed SDK client (no network, no API key)."""

from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from src.agents.shared.anthropic_client import REFUSAL_FALLBACK_BETA, AnthropicProvider
from src.agents.shared.llm_client import LLMConfigError, LLMOutputError, LLMRefusalError, LLMUnavailableError, Tier
from src.agents.shared.schemas import GroundedAnswer

REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
ANSWER = GroundedAnswer(answerable=True, claims=[{"text": "x", "source_ids": ["S1"]}])


def response(model="claude-opus-5-5", stop_reason="end_turn", parsed=ANSWER, details=None):
    usage = SimpleNamespace(
        input_tokens=900, output_tokens=60, cache_read_input_tokens=700, cache_creation_input_tokens=0
    )
    return SimpleNamespace(
        model=model,
        stop_reason=stop_reason,
        parsed_output=parsed,
        usage=usage,
        stop_details=details,
        _request_id="req_1",
    )


class StubMessages:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)  # responses or exceptions, consumed in order
        self.calls = []

    async def parse(self, **kwargs):
        self.calls.append(kwargs)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def provider(outcomes, fallback="claude-sonnet-5-5"):
    stub = StubMessages(outcomes)
    client = SimpleNamespace(beta=SimpleNamespace(messages=stub))
    p = AnthropicProvider(
        strong_model="claude-opus-5-5",
        fast_model="claude-haiku-5-5",
        fallback_model=fallback,
        timeout_s=5,
        max_retries=0,
        client=client,
    )
    return p, stub


async def call(p, tier=Tier.strong):
    return await p.generate_structured(tier=tier, system="SYS", user="USER", schema=GroundedAnswer)


async def test_strong_tier_request_shape_and_result():
    p, stub = provider([response()])
    result = await call(p)
    kw = stub.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["system"] == [{"type": "text", "text": "SYS", "cache_control": {"type": "ephemeral"}}]
    assert kw["messages"] == [{"role": "user", "content": "USER"}]
    assert kw["output_format"] is GroundedAnswer
    assert kw["betas"] == [REFUSAL_FALLBACK_BETA] and kw["fallbacks"] == "default"
    assert result.parsed is ANSWER and result.usage.cache_read_input_tokens == 700
    assert result.request_id == "req_1" and result.fallback_used is False


async def test_fast_tier_uses_haiku_without_server_fallbacks():
    p, stub = provider([response(model="claude-haiku-5-5")])
    await call(p, Tier.fast)
    assert stub.calls[0]["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in stub.calls[0] and "betas" not in stub.calls[0]


async def test_refusal_and_truncation_are_typed_errors():
    p, _ = provider([response(stop_reason="refusal", parsed=None, details=SimpleNamespace(category="bio"))])
    with pytest.raises(LLMRefusalError) as e:
        await call(p)
    assert e.value.category == "bio"
    p, _ = provider([response(stop_reason="max_tokens", parsed=None)])
    with pytest.raises(LLMOutputError):
        await call(p)


@pytest.mark.parametrize(
    "error",
    [
        anthropic.RateLimitError("rl", response=httpx2.Response(429, request=REQ), body=None),
        anthropic.APITimeoutError(request=REQ),
        anthropic.InternalServerError("boom", response=httpx2.Response(500, request=REQ), body=None),
    ],
)
async def test_transient_error_falls_back_to_secondary_model_once(error):
    p, stub = provider([error, response(model="claude-sonnet-5-5")])
    result = await call(p)
    assert [c["model"] for c in stub.calls] == ["claude-opus-5-5", "claude-sonnet-5-5"]
    assert result.fallback_used and result.model == "claude-sonnet-5-5"


async def test_transient_error_without_fallback_model_raises():
    p, _ = provider([anthropic.APITimeoutError(request=REQ)], fallback=None)
    with pytest.raises(LLMUnavailableError):
        await call(p)


async def test_auth_error_is_config_error_and_not_retried_on_fallback():
    p, stub = provider([anthropic.AuthenticationError("bad", response=httpx2.Response(401, request=REQ), body=None)])
    with pytest.raises(LLMConfigError):
        await call(p)
    assert len(stub.calls) == 1
