"""Query planning.

Attempt 1 is deterministic: the question plus glossary expansion (the best measured
setup, Phase 7). Only when the grader finds the evidence insufficient does attempt 2
ask the fast model to rewrite the question into English search queries — the
corpus is English, and the rewrite can use what attempt 1 found (and did not find).
"""

from __future__ import annotations

import re
from html import escape

from pydantic import BaseModel, Field

from src.glossary.bridge import QueryBridge
from src.llm.base import LLMProvider, Tier
from src.services.retrieval import prepare_query

RETRIEVAL_MODE = "semantic"

REWRITE_PROMPT = """\
You write search queries for an English anatomy-of-yoga reference book. The first search for \
the user's question returned weak matches. Rewrite the question into one to three short \
English search queries that use the book's vocabulary: English and Sanskrit pose names \
(e.g. "Vrksasana Tree Pose"), muscle and joint names, and section words such as "Cautions", \
"Breathing", "Working", "Lengthening", "Classification and Level". Translate Turkish questions. \
Each query should target one aspect of the question. Do not answer the question.
"""

_QUESTION = re.compile(r"<question>\n(.*?)\n</question>", re.S)


class QueryRewrite(BaseModel):
    queries: list[str] = Field(description="One to three English search queries", min_length=1, max_length=3)

    @classmethod
    def fake_response(cls, user: str) -> QueryRewrite:
        m = _QUESTION.search(user)
        return cls(queries=[m.group(1) if m else user])


def first_queries(question: str, bridge: QueryBridge | None) -> list[str]:
    query, _ = prepare_query(question, RETRIEVAL_MODE, bridge)
    return [query]


async def rewrite_queries(llm: LLMProvider, question: str, weak_sections: list[str]) -> list[str]:
    seen = "\n".join(f"- {escape(s)}" for s in weak_sections[:5])
    user = f"<weak_matches>\n{seen}\n</weak_matches>\n\n<question>\n{escape(question)}\n</question>"
    result = await llm.generate_structured(
        tier=Tier.fast, system=REWRITE_PROMPT, user=user, schema=QueryRewrite, max_tokens=512,
    )
    return [q.strip() for q in result.parsed.queries if q.strip()][:3]
