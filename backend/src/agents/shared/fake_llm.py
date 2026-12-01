"""Deterministic stand-in for development without an API key and for tests.

It does not understand anything: for GroundedAnswer it cites the first sources
it is given and copies their first sentence as the "claim". That exercises the
whole pipeline (retrieval -> prompt -> structured output -> citation checks ->
API) with no network. Never use its numbers as answer quality.
"""

from __future__ import annotations

import re

from src.agents.shared.llm_client import LLMResult, LLMUsage, T, Tier

_SOURCE = re.compile(r'<source id="(S\d+)"[^>]*>\s*(.*?)\s*</source>', re.S)
_SENTENCE = re.compile(r"(?<=[.!?])\s")


class FakeLLMProvider:
    name = "fake"

    def __init__(self, max_claims: int = 2) -> None:
        self.max_claims = max_claims
        self.calls: list[dict] = []

    def model_for(self, tier: Tier) -> str:
        return f"fake-{tier.value}"

    async def generate_structured(
        self, *, tier: Tier, system: str, user: str, schema: type[T], max_tokens: int = 16000
    ) -> LLMResult[T]:
        self.calls.append({"tier": tier, "system": system, "user": user, "schema": schema.__name__})
        # Schemas other than GroundedAnswer provide their own deterministic stand-in.
        if (fake := getattr(schema, "fake_response", None)) is not None:
            return LLMResult(parsed=fake(user), model=self.model_for(tier))
        sources = _SOURCE.findall(user)
        claims = [
            {"text": _SENTENCE.split(text.strip())[0][:300], "source_ids": [sid]}
            for sid, text in sources[: self.max_claims]
            if text.strip()
        ]
        parsed = schema.model_validate(
            {
                "answerable": bool(claims),
                "claims": claims,
                "missing_information": None if claims else "No sources were provided.",
            }
        )
        return LLMResult(parsed=parsed, model=self.model_for(tier), usage=LLMUsage(input_tokens=len(user) // 4))
