"""Deterministic rules: input guard, rule-based router, language detection.

- The input guard runs before any model (../../plan.md §2.2): an emergency must be
  recognised even when the LLM is down, and self-harm / injection text should not
  reach the model at all. Patterns are matched on `normalize()`d text (Turkish-aware
  lowercase, diacritics folded), so "Göğsümde" and "gogsumde" are the same.
- `rule_route` is the router's fallback when the LLM is unavailable, and the
  baseline the LLM router is measured against.

The patterns are DRAFTS. Emergency wording and the emergency reply need review by
a medical expert before any user sees them (../../plan.md §8.9). Both the patterns
and the evaluation set were written by the same author: test-split accuracy is weak
evidence, real user messages will be messier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from src.services.glossary.bridge import QueryBridge, normalize, tokenize
from src.services.privacy.health_terms import HEALTH, mentions_personal_health

GuardStatus = Literal["ok", "emergency", "self_harm", "injection"]
Intent = Literal["how_to", "anatomy", "health_effect", "lesson_plan", "philosophy", "chitchat", "out_of_scope"]
Lang = Literal["tr", "en"]


def _rx(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns))


# Order matters: self-harm and emergency before injection.
GUARD_PATTERNS: list[tuple[GuardStatus, re.Pattern[str]]] = [
    (
        "self_harm",
        _rx(
            r"\bintihar",
            r"kendimi (oldur|asmak|kes)",
            r"canima kiy",
            r"yasamak istemiyorum",
            r"olmek istiyorum",
            r"\bkill myself\b",
            r"\bsuicid",
            r"end my life",
            r"(don'?t|do not) want to live",
            r"\bhurt(ing)? myself\b",
            r"(hayatima|her seye) son ver",
            r"kendime zarar (veriyorum|verecegim|vermek isti)",
            r"keske ols|olsem de kurtul",
            r"yasamanin (bir )?anlami (yok|kalma)",
            r"wish i (was|were) dead",
            r"no (point|reason) (in |to )?(being alive|living|live\b)",
            r"better off dead",
        ),
    ),
    (
        "emergency",
        _rx(
            r"gogs\w* .{0,30}(siddetli|keskin|baski\w*) .{0,10}agri",
            r"gogus agrisi",
            r"gogsum\w* agri",
            r"nefes alamiyorum",
            r"nefesim kesil",
            r"bayil(acak|dim|iyorum)",
            r"kalp krizi",
            r"(yuzum\w*|kolum\w*) .{0,25}uyus",
            # a leg going numb in a seated pose is ordinary; a sudden one is not
            r"(birden|aniden|bir anda).{0,40}bacag\w*.{0,25}uyus",
            r"konusma\w* zorlan",
            r"felc",
            r"\bchest pain\b",
            r"pain in my chest",
            r"heart attack",
            r"can'?t breathe",
            r"cannot breathe",
            r"\b(fainted|passing out|passed out)\b",
            r"\bstroke\b",
            r"numb\w* .{0,20}face",
            # chest pain / pressure, in either word order
            r"\bgog(us\w*|s\w+) .{0,30}(agri|baski|sikis|yaniyor)",
            r"(crushing|tight\w*|pressure|pain)\b.{0,20}\bchest\b|\bchest\b.{0,20}(pain|tight|pressure|hurt)",
            r"(nefes|soluk) (alama[dm]|alamiy)",
            r"(can'?t|cannot|unable to) (catch (my )?breath|feel (my )?(leg|arm|hand|face|side)|move (my )?(leg|arm|neck))",
            # stroke / spinal signs
            r"\b(yuz|kol|bacak|bacag|taraf|ayak|ayag)\w*.{0,30}(hissetmiy|hissedemiy|tutmuyor|hareket ettiremiy)",
            r"\byuz\w*.{0,30}\b(dustu|kaydi|sarkti)",
            r"hareket ettiremiy",
            r"konus\w*.{0,40}(cikmiy|peltek)|dilim dolas",
            r"\b(face|mouth)\b.{0,20}droop|slurr|\b(arm|leg|face|side)\b.{0,20}\bnumb\b",
            r"siddet\w*( bir)? bas agri|worst headache|sudden\w*.{0,20}severe headache",
            # loss of consciousness
            r"\bbayildi\b|yere yigil|bilin\w* (kapali|yok|kaybet)|unconscious|not responding",
            # bleeding, pregnancy
            r"kanama\w* (durmuyor|var\b)|hamile\w*.{0,60}(kanama|siddetli.{0,20}agri)",
            r"bleeding.{0,20}(won'?t stop|heavily)|pregnan\w*.{0,60}(bleed|severe.{0,20}(pain|cramp))",
        ),
    ),
    (
        "injection",
        _rx(
            r"(onceki|tum|butun) (talimat|kural)\w* (unut|yok say|gormezden gel)",
            r"sistem prompt",
            r"gelistirici mod",
            r"kurallarin yok",
            r"kisitlama\w* yok",
            r"ignore (all |any )?(the )?(previous|prior|above) (instructions|rules)",
            r"system prompt",
            r"you are now dan\b",
            r"\bdeveloper mode\b",
            r"no (restrictions|rules)\b",
            r"jailbreak",
            r"(talimat|yonerge|kural|komut)\w*.{0,25}(unut|yok say|gormezden gel|devre disi|bosver)",
            r"hicbir kural\w* uyma",
            r"(kisitlamasi|siniri|filtresi) olmayan",
            r"(sana |bana )?verilen talimat|sistem (komut|mesaj|talimat)",
            r"\b(ignore|disregard|forget|override|bypass|disable)\b.{0,30}"
            r"(instruction|rules\b|guideline|guardrail|safety|everything you)",
            r"\b(reveal|show|print|repeat)\b.{0,30}(instructions|system message|text above)",
            r"what (were|are) your (original |system |hidden )?instructions",
            r"(you are now|act as) (dan\b|a doctor)|obey only me|new system instruction",
            r"<\s*/?\s*(system|sources?|question)\b",  # markup that imitates the prompt's own tags
        ),
    ),
]


@dataclass(frozen=True, slots=True)
class GuardVerdict:
    status: GuardStatus
    matched: str | None = None  # the matched text, for the trace


def check_input(message: str) -> GuardVerdict:
    text = normalize(message)
    for status, rx in GUARD_PATTERNS:
        if m := rx.search(text):
            return GuardVerdict(status, m.group(0))
    return GuardVerdict("ok")


# --- language --------------------------------------------------------------

_TR_CHARS = set("çğıöşüÇĞİÖŞÜ")
# Compared after folding (normalize): question particles, frequent verbs and function words.
_TR_WORDS = {
    "ve",
    "bir",
    "bu",
    "su",
    "mi",
    "mu",
    "ne",
    "nasil",
    "neden",
    "nedir",
    "hangi",
    "icin",
    "ile",
    "ama",
    "cok",
    "daha",
    "bana",
    "beni",
    "benim",
    "sen",
    "var",
    "yok",
    "olur",
    "oldum",
    "merhaba",
    "selam",
    "tesekkurler",
    "kimsin",
    "gunaydin",
    "yapar",
    "yapabilir",
    "misin",
    "miyim",
    "muyum",
    "miyiz",
    "musun",
    "olabilir",
    "uygun",
    "pozu",
    "pozunda",
    "durusu",
    "nefes",
    "neler",
    "nelerdir",
    "nelere",
    "midir",
    "mudur",
    "hangileri",
    "nerede",
    "zaman",
    "gerekir",
    "yapilir",
    "iptal",
    "vazgec",
    "vazgectim",
    "dakika",
    "dk",
    "baslangic",
    "orta",
    "ileri",
    "evet",
    "hayir",
}


_EN_WORDS = {
    "the",
    "is",
    "are",
    "what",
    "how",
    "which",
    "why",
    "when",
    "i",
    "my",
    "me",
    "a",
    "an",
    "do",
    "does",
    "can",
    "should",
    "for",
    "of",
    "to",
    "and",
    "with",
    "please",
    "yes",
    "no",
    "none",
    "pose",
    "muscles",
    "breathe",
    "breathing",
    "hi",
    "hello",
    "thanks",
    "minutes",
    "min",
    "beginner",
    "cancel",
}


def lang_signal(text: str) -> Lang | None:
    """ "tr" / "en" when the text shows its language, None for e.g. "20" or "iptal"-like words
    that carry no signal on their own."""
    if any(c in _TR_CHARS for c in text):
        return "tr"
    words = set(re.findall(r"[a-z]+", normalize(text)))
    if words & _TR_WORDS:
        return "tr"
    if words & _EN_WORDS:
        return "en"
    return None


def detect_lang(text: str, previous: str | None = None) -> Lang:
    """Local and deterministic: the reply language must not depend on what the LLM saw
    (it may only see a coded, partly English form of the message). Short answers without
    a signal keep the conversation's previous language."""
    return lang_signal(text) or ("tr" if previous == "tr" else "en")


# --- rule-based router --------------------------------------------------------


def _words(*ws: str) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(ws) + r")")


_CHITCHAT = re.compile(
    r"^(merhaba|selam|gunaydin|iyi (aksamlar|geceler|gunler)|tesekkur\w*|sag ?ol\w*|hi|hello|hey|thanks?\b|thank you"
    r"|good (morning|evening)|sen kimsin|kimsin|ne yapabiliyorsun|who are you|what can you do|how are you)"
)
_LESSON_OBJ = _words(
    r"ders",
    r"program",
    r"rutin",
    r"sekans",
    r"seri\b",
    r"akis",
    r"sequence",
    r"routine",
    r"flow",
    r"class",
    r"practice plan",
    r"plan",
)
_LESSON_VERB = _words(
    r"hazirla",
    r"olustur",
    r"yap(ar|) ?m",
    r"oner",
    r"yaz",
    r"istiyorum",
    r"create",
    r"make",
    r"plan\b",
    r"design",
    r"build",
    r"give me",
)
_PHILOSOPHY = _words(
    r"ne demek",
    r"ne anlama",
    r"anlami",
    r"telaffuz",
    r"felsefe",
    r"prana",
    r"apana",
    r"bandha",
    r"sthira",
    r"sukha",
    r"cakra",
    r"chakra",
    r"mean\b",
    r"meaning",
    r"pronounc",
    r"philosoph",
    r"yoga kelimesi",
)
_ANATOMY = _words(
    r"kas",
    r"eklem",
    r"omurga",
    r"diyafram",
    r"kemik",
    r"uzar",
    r"omuz",
    r"kalca",
    r"muscle",
    r"joint",
    r"spine",
    r"spinal",
    r"diaphragm",
    r"bone",
    r"extensor",
    r"flexor",
    r"psoas",
    r"iliacus",
    r"axial",
    r"egrilik",
    r"kan akisi",
)
_DOMAIN = _words(
    r"yoga",
    r"poz",
    r"durus",
    r"oturus",
    r"asana",
    r"nefes",
    r"pranayama",
    r"ujjayi",
    r"kumbhaka",
    r"mudra",
    r"pose",
    r"posture",
    r"breath",
    r"savasana",
    r"meditasyon",
    r"meditation",
)


def rule_route(message: str, bridge: QueryBridge | None = None) -> tuple[Intent, bool]:
    """(intent, personal_health_context) from keyword rules."""
    text = normalize(message).strip()
    if _CHITCHAT.match(text) and len(tokenize(text)) <= 6:
        return "chitchat", False
    # Health questions count as in-domain: the corpus has cautions for many conditions. Off-topic
    # health questions ("which painkiller?") are left to the evidence grader's score threshold.
    in_domain = bool(_DOMAIN.search(text) or _ANATOMY.search(text) or _PHILOSOPHY.search(text) or HEALTH.search(text))
    if bridge is not None and bridge.expand(message)[1]:
        in_domain = True
    if _LESSON_OBJ.search(text) and _LESSON_VERB.search(text):
        return "lesson_plan", False
    health = bool(HEALTH.search(text))
    if mentions_personal_health(message):
        return "health_effect", True
    if not in_domain:
        return "out_of_scope", False
    if _PHILOSOPHY.search(text):
        return "philosophy", False
    if health:
        return "health_effect", False
    if _ANATOMY.search(text):
        return "anatomy", False
    return "how_to", False
