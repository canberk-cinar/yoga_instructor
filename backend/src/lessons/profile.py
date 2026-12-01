"""Profile intake for lesson plans (../../plan.md §2.4), deterministic — no LLM.

Required: duration, level, goal, health. At most 2 question rounds, at most 3 questions
per round (one message). After that: conservative defaults (beginner, 20 min, general
goal) — EXCEPT health, which is never assumed: unknown health -> no plan (fail-closed).

Safe mode (§8.9): any reported health condition, pregnancy or age 65+ -> no plan.
Only parsed fields are kept (duration, level, goal, health = none | reported); the user's
words are not stored. Intake runs as ordinary turns, not LangGraph `interrupt()`: an
answer then still passes the input guard and the privacy gate, and no resume value
(raw text) is written to the checkpoint.
"""

from __future__ import annotations

import re

from src.glossary.bridge import normalize

REQUIRED = ("health", "duration", "level", "goal")  # asking order: safety first
DEFAULTS = {"duration": 20, "level": "beginner", "goal": "general"}
MAX_ROUNDS = 2
MAX_QUESTIONS = 3
LEVELS = ("beginner", "intermediate", "advanced")
GOALS = ("flexibility", "strength", "stress", "sleep", "back", "balance", "general")

_DURATION = re.compile(r"\b(\d{1,3})\s*(?:-|')?\s*(dk|dakika\w*|min\w*)\b")
_HOUR = [(re.compile(r"\byarim saat"), 30), (re.compile(r"\b(bir|1) saat"), 60), (re.compile(r"\bhalf an hour"), 30),
         (re.compile(r"\b(an|one) hour"), 60), (re.compile(r"\bceyrek saat"), 15)]
_LEVEL = [("beginner", re.compile(r"\b(baslangic|yeni basla\w*|acemi|hic yapmadim|beginner|new to yoga)")),
          ("intermediate", re.compile(r"\b(orta\b|orta seviye|intermediate)")),
          ("advanced", re.compile(r"\b(ileri\b|ileri seviye|deneyimli|advanced|experienced)"))]
_GOAL = [("flexibility", re.compile(r"\b(esnek\w*|flexib\w*)")),
         ("strength", re.compile(r"\b(guc\w*|kuvvet\w*|strength|strong)")),
         ("stress", re.compile(r"\b(stres\w*|rahatla\w*|gevse\w*|stress|relax\w*)")),
         ("sleep", re.compile(r"\b(uyku\w*|uyumak|sleep)")),
         ("back", re.compile(r"\b(sirt\w*|omurga|duruş|postur\w*|back)")),
         ("balance", re.compile(r"\b(denge\w*|balance)")),
         ("general", re.compile(r"\b(genel|farketmez|fark etmez|any|general)"))]
# "No health issue" must be explicit: a wrong "none" is the unsafe error, so a bare "no" inside
# a sentence ("I have no idea") does not count — only a short answer or an explicit phrase.
_NONE_ANSWERS = {"yok", "hayir", "yok hayir", "hicbiri", "hicbir sey", "none", "no", "nope", "nothing", "no none"}
_HEALTH_NONE = re.compile(
    r"\b(saglik (sorunum|problemim|durumum|sikayetim) yok|hicbir (saglik )?(sorun|problem|rahatsizlik|sikayet)\w* yok"
    r"|sagligim yerinde|saglikliyim|yaralanmam yok|no (health )?(issues?|problems?|conditions?|injur\w*)"
    r"|i'?m healthy|i am healthy)")
_SENIOR = re.compile(r"\b(6[5-9]|[7-9]\d)\s*(yas\w*|years?)|\b(65|altmis bes)\s*(yas )?(ustu|uzeri|over|\+)")


def extract(text: str) -> dict:
    """Fields found in one message. `health` only as "none" here; reported health comes from
    the privacy gate's detection (coded conditions / personal health), not from this parser."""
    t = normalize(text)
    out: dict = {}
    if m := _DURATION.search(t):
        out["duration"] = max(10, min(90, int(m.group(1))))
    else:
        for rx, minutes in _HOUR:
            if rx.search(t):
                out["duration"] = minutes
                break
    for level, rx in _LEVEL:
        if rx.search(t):
            out["level"] = level
            break
    for goal, rx in _GOAL:
        if rx.search(t):
            out["goal"] = goal
            break
    if _SENIOR.search(t):
        out["health"] = "reported"
        out["senior"] = True
    elif re.sub(r"[^a-z ]", "", t).strip() in _NONE_ANSWERS or _HEALTH_NONE.search(t):
        out["health"] = "none"
    return out


QUESTIONS = {
    "health": {"tr": "Bilmem gereken bir sağlık durumun, yaralanman, hamileliğin var mı ya da 65 yaşın üstünde misin? "
                     "(Yoksa \"yok\" yazman yeterli.)",
               "en": "Do you have any health condition, injury or pregnancy, or are you over 65? (\"none\" is fine.)"},
    "duration": {"tr": "Ders kaç dakika sürsün? (ör. 20)", "en": "How many minutes should the class be? (e.g. 20)"},
    "level": {"tr": "Seviyen nedir: başlangıç, orta, ileri?", "en": "Your level: beginner, intermediate or advanced?"},
    "goal": {"tr": "Hedefin ne: esneklik, güç, stres, uyku, sırt, denge ya da genel?",
             "en": "Your goal: flexibility, strength, stress, sleep, back, balance or general?"},
}


def missing(profile: dict) -> list[str]:
    return [f for f in REQUIRED if f not in profile]


def questions(fields: list[str], lang: str) -> str:
    return "\n".join(f"- {QUESTIONS[f].get(lang, QUESTIONS[f]['en'])}" for f in fields[:MAX_QUESTIONS])


def apply_defaults(profile: dict) -> tuple[dict, list[str]]:
    """Fill duration / level / goal; never health. Returns (profile, defaulted fields)."""
    filled = [f for f in DEFAULTS if f not in profile]
    return {**{f: DEFAULTS[f] for f in filled}, **profile}, filled
