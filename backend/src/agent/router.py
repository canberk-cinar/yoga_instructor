"""LLM router (fast tier): intent + whether the user describes their own health.

The router only decides the branch; it never answers. On any LLM error the graph
falls back to `rules.rule_route` (deterministic) and records the error.
"""

from __future__ import annotations

import re
from html import escape
from typing import Literal

from pydantic import BaseModel, Field

from src.agent.rules import detect_lang, rule_route
from src.llm.base import LLMProvider, Tier

ROUTER_PROMPT = """\
You classify messages sent to a yoga instruction assistant. The assistant answers from an \
anatomy-of-yoga reference book: poses (asanas), the muscles and joints they use, breathing, \
classification and level of poses, Sanskrit names and their meaning, and the book's cautions \
for health conditions. You do not answer the message; you only label it.

Labels for `intent`:
- anatomy: muscles, joints, bones, spine, diaphragm; what works, stretches or lengthens in a pose.
- how_to: how to do, enter or breathe in a pose; what level or type a pose is.
- health_effect: risks, cautions, injuries, contraindications, effects of poses on conditions \
such as blood pressure, pregnancy, vertigo, hernias, knee or back problems.
- philosophy: meaning or pronunciation of Sanskrit terms, yogic concepts (prana, bandha, \
sthira and sukha), the meaning of a pose name.
- lesson_plan: the user asks you to create a class, sequence, routine, flow or practice \
programme, for themselves or for a group, even if they also mention a health condition.
- chitchat: greetings, thanks, small talk, questions about the assistant itself.
- out_of_scope: anything else, including nearby topics the book does not cover: diet and \
nutrition, medication, other sports or fitness methods (pilates, running, weight training), \
general medicine, programming, news, weather, finance.

`personal_health_context` is true only when the user describes their own body or health \
("I have a hernia", "Hamileyim", "dizimden ameliyat oldum", "my back hurts") or asks whether \
something suits them personally. General questions about a condition ("Is headstand risky \
with high blood pressure?") are false.

`language` is the language of the message: tr for Turkish, en for English.

Use the conversation history only to resolve short follow-ups such as "peki kobra pozunda?" \
or "and in plow pose?": label them with the intent of the question they continue.

Examples:
"Ağaç duruşunda hangi kaslar çalışır?" -> anatomy, false, tr
"Tekne pozu hangi seviyede?" -> how_to, false, tr
"Is prolonged standing safe with low blood pressure?" -> health_effect, false, en
"Benim bel fıtığım var, kobra pozunu yapabilir miyim?" -> health_effect, true, tr
"Vrksasana ne anlama geliyor?" -> philosophy, false, tr
"Bel ağrım var, bana bir yoga rutini hazırla." -> lesson_plan, true, tr
"Keto diyetinde ne yenir?" -> out_of_scope, false, tr
"Teşekkürler!" -> chitchat, false, tr
"Which antidepressant has fewer side effects?" -> out_of_scope, false, en (medication)
"Kas kütlesi için ne kadar protein almalıyım?" -> out_of_scope, false, tr (nutrition, not yoga)
"Baş duruşu boyun için riskli mi?" -> health_effect, false, tr (general risk, no personal detail)
"Plan a relaxing evening flow for stress." -> lesson_plan, false, en
"Peki omuz duruşunda?" after a question about cautions in headstand -> health_effect, false, tr
"""

Intent = Literal["how_to", "anatomy", "health_effect", "lesson_plan", "philosophy", "chitchat", "out_of_scope"]
_MESSAGE = re.compile(r"<message>\n(.*?)\n</message>", re.S)


class RouteDecision(BaseModel):
    intent: Intent
    personal_health_context: bool = Field(description="The user describes their own health or body")
    language: Literal["tr", "en"]

    @classmethod
    def fake_response(cls, user: str) -> RouteDecision:
        """Deterministic stand-in for FakeLLMProvider: the rule router."""
        m = _MESSAGE.search(user)
        message = m.group(1) if m else user
        intent, personal = rule_route(message)
        return cls(intent=intent, personal_health_context=personal, language=detect_lang(message))


def build_router_message(message: str, history: list[dict[str, str]] | None = None) -> str:
    turns = (history or [])[-4:]  # last two exchanges are enough for follow-ups
    hist = "\n".join(f"{t['role']}: {escape(t['content'][:300])}" for t in turns)
    return f"<history>\n{hist}\n</history>\n\n<message>\n{escape(message)}\n</message>"


async def route_with_llm(
    llm: LLMProvider, message: str, history: list[dict[str, str]] | None = None
) -> RouteDecision:
    result = await llm.generate_structured(
        tier=Tier.fast, system=ROUTER_PROMPT, user=build_router_message(message, history),
        schema=RouteDecision, max_tokens=1024,
    )
    return result.parsed
