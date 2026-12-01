"""The JSON shapes the LLM is asked to return, validated on the way back in.

Each schema may define `fake_response(user)`: the deterministic stand-in FakeLLMProvider
returns (development without an API key, tests). The lesson plan shape is a domain model
(services/lessons/plan.py), because its validator and the baseline planner use it too.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from src.agents.shared.rules import detect_lang, rule_route

Intent = Literal["how_to", "anatomy", "health_effect", "lesson_plan", "philosophy", "chitchat", "out_of_scope"]
_MESSAGE = re.compile(r"<message>\n(.*?)\n</message>", re.S)
_QUESTION = re.compile(r"<question>\n(.*?)\n</question>", re.S)


class RouteDecision(BaseModel):
    """intent_router: which branch, and whether the user describes their own health."""

    intent: Intent
    personal_health_context: bool = Field(description="The user describes their own health or body")
    language: Literal["tr", "en"]

    @classmethod
    def fake_response(cls, user: str) -> RouteDecision:
        m = _MESSAGE.search(user)
        message = m.group(1) if m else user
        intent, personal = rule_route(message)
        return cls(intent=intent, personal_health_context=personal, language=detect_lang(message))


class QueryRewrite(BaseModel):
    """qa: English search queries for the second retrieval attempt."""

    queries: list[str] = Field(description="One to three English search queries", min_length=1, max_length=3)

    @classmethod
    def fake_response(cls, user: str) -> QueryRewrite:
        m = _QUESTION.search(user)
        return cls(queries=[m.group(1) if m else user])


class Claim(BaseModel):
    text: str = Field(description="One statement, in the language of the question")
    source_ids: list[str] = Field(description='Ids of the supporting sources, e.g. ["S1", "S3"]')


class GroundedAnswer(BaseModel):
    """qa: an answer as claims, each citing source ids (S1..Sn) of the given context."""

    answerable: bool = Field(description="False when the sources do not (fully) answer the question")
    claims: list[Claim]
    missing_information: str | None = Field(
        default=None, description="What the sources do not cover, when answerable is false"
    )
