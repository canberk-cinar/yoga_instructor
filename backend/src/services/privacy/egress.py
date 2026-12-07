"""Egress guard: what of a user's message may leave the system (../../plan.md §8.8).

Every user-originated text that goes into an LLM payload passes `prepare_outbound`:
1. PII is masked: e-mail, phone, IBAN, Turkish national id (checksum-validated).
2. If the message describes the user's own health:
   - no consent  -> blocked ("consent_required"): nothing is sent;
   - consent     -> the health words are replaced by condition labels; if health wording
                    remains that the condition list does not know -> blocked ("uncoded_health").
3. Red-flag conditions are reported so the graph can refer without any LLM call.

Limits: names, addresses and free-text identifiers are not detected; keyword rules miss
paraphrases. This lowers the risk; it does not make data anonymous (§8.8 "Sınırlar").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.services.glossary.bridge import normalize, tokenize
from src.services.privacy.conditions import ConditionCoder
from src.services.privacy.health_terms import PERSONAL, mentions_personal_health

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IBAN = re.compile(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.I)
_PHONE = re.compile(
    r"(?<!\d)(?:\+?90[\s-]?)?\(?0?5\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)|\+\d{1,3}[\s-]?\d[\d\s-]{7,}\d"
)
_ELEVEN_DIGITS = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")


def is_tc_kimlik(s: str) -> bool:
    d = [int(c) for c in s]
    if len(d) != 11 or d[0] == 0:
        return False
    return ((sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 == d[9]) and (sum(d[:10]) % 10 == d[10])


def mask_pii(text: str) -> tuple[str, list[str]]:
    found: list[str] = []

    def sub(rx: re.Pattern[str], label: str, s: str, check=None) -> str:
        def repl(m: re.Match[str]) -> str:
            if check and not check(m.group()):
                return m.group()
            found.append(label)
            return f"[{label}]"

        return rx.sub(repl, s)

    text = sub(_EMAIL, "email", text)
    text = sub(_IBAN, "iban", text)
    text = sub(_ELEVEN_DIGITS, "national_id", text, is_tc_kimlik)
    text = sub(_PHONE, "phone", text)
    return text, found


@dataclass(slots=True)
class Outbound:
    text: str  # what may be sent (empty when blocked)
    personal_health: bool = False
    conditions: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    pii: list[str] = field(default_factory=list)
    blocked: str | None = None  # consent_required | uncoded_health


_BRACKETS = re.compile(r"\[[^\]]*\]")
# Medical details the condition list does not code; with consent they still must not leave (§8.8 table).
_MEDICAL = re.compile(
    r"\b(?:ilac|hap\b|tablet|dozaj|doz\b|mg\b|recete|doktor|hekim|hastane|tedavi|teshis|tani\b|tanisi|kemoterapi"
    r"|medication|medicine|pill|dosage|prescri|doctor|physician|hospital|treatment|diagnos|chemotherapy)"
)


# Alias words that end in -m without being first person (asthma, joint, glaucoma, rhythm).
_BASE_M = {"astim", "eklem", "glokom", "ritim"}


def _first_person(surface: str) -> bool:
    """Turkish 1st-person forms end in -m after folding: tansiyonum, hamileyim, belim, dizim."""
    return any(t.endswith("m") and t not in _BASE_M for t in tokenize(surface))


def _residual_health(text: str) -> bool:
    rest = _BRACKETS.sub(" ", text)
    return mentions_personal_health(rest) or bool(_MEDICAL.search(normalize(rest)))


def prepare_outbound(
    message: str, coder: ConditionCoder | None, health_consent: bool, *, health_hint: bool = False
) -> Outbound:
    """`health_hint`: the similarity guard read the message as the user's own health; it can only
    make the message personal, never public."""
    masked, pii = mask_pii(message)
    hits = coder.find(masked) if coder else []
    norm = normalize(masked)
    # Personal: health words + first-person marker, or a known condition said in first person
    # ("hamileyim", "tansiyonum", "belim" — Turkish 1st-person forms end in -m after folding).
    personal = (
        health_hint
        or mentions_personal_health(masked)
        or bool(
            hits and (PERSONAL.search(norm) or _MEDICAL.search(norm) or any(_first_person(h.surface) for h in hits))
        )
    )
    codes = list(dict.fromkeys(h.code for h in hits))
    red = [c for c in codes if coder and coder.by_code[c].is_red_flag]
    if not personal:
        return Outbound(masked, False, codes, [], pii)
    if not health_consent:
        return Outbound("", True, codes, red, pii, blocked="consent_required")
    if not hits or coder is None:
        return Outbound("", True, [], [], pii, blocked="uncoded_health")
    replaced = coder.replace(masked, hits)
    if _residual_health(replaced):
        return Outbound("", True, codes, red, pii, blocked="uncoded_health")
    return Outbound(replaced, True, codes, red, pii)
