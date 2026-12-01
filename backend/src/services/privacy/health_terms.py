"""Keyword rules that detect a user describing their own health (pure, deterministic).

Used by the egress guard (services/privacy/egress.py) and by the agent's gate and rule router.
Keyword rules miss paraphrases: a first filter, not a classifier.
"""

from __future__ import annotations

import re

from src.services.glossary.bridge import normalize


def _words(*ws: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(ws) + r")")


PERSONAL = _words(
    r"benim",
    r"bende",
    r"hamileyim",
    r"oldum",
    r"\w+(im|um|um|im) var",
    r"bana uygun",
    r"miyim",
    r"yapsam",
    r"basim donuyor",
    r"i have",
    r"\bmy\b",
    r"for me",
    r"i'?m pregnant",
    r"i am pregnant",
    r"me hurt",
    r"hurts",
)
HEALTH = _words(
    r"agri",
    r"fitik",
    r"fitig",
    r"bayil",
    r"tansiyon",
    r"hamile",
    r"ameliyat",
    r"vertigo",
    r"sakat",
    r"yaralan",
    r"menisk",
    r"yirt",
    r"risk",
    r"tehlike",
    r"zarar",
    r"dikkat",
    r"kacin",
    r"onerilmez",
    r"bas donmesi",
    r"denge bozuk",
    r"pain",
    r"hurt",
    r"injur",
    r"pregnan",
    r"blood pressure",
    r"surgery",
    r"tear",
    r"caution",
    r"safe",
    r"danger",
    r"contraindicat",
)


def mentions_personal_health(message: str) -> bool:
    """The user describes their own health ("bel fıtığım var", "I have high blood pressure").

    Used before any model call: without consent such a message must not leave the
    system (../../plan.md §8.8 item 6). Keyword rules miss paraphrases, so this is a
    first filter, not the egress guard the plan asks for."""
    text = normalize(message)
    return bool(HEALTH.search(text) and PERSONAL.search(text))
