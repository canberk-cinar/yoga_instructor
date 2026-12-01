"""Consent texts (seeds/consent/*.md) and their sha256 — pure, no DB.

A grant must name the exact text version the user saw; its sha256 is stored with the grant,
so later edits to the text cannot change what was consented to. Texts are DRAFTS pending
legal review (KVKK m.6, m.9, m.10).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from src.config import SEEDS_DIR
from src.shared.constants import CONSENT_SCOPES

CONSENT_DIR = SEEDS_DIR / "consent"
TEXT_VERSION = "2026-12-01-draft"


@dataclass(frozen=True, slots=True)
class ConsentText:
    scope: str
    version: str
    lang: str
    text: str
    sha256: str


class ConsentTextMismatch(ValueError):
    """The client did not show the current text (wrong version or hash)."""


def consent_text(scope: str, lang: str = "tr") -> ConsentText:
    if scope not in CONSENT_SCOPES:
        raise KeyError(scope)
    raw = (CONSENT_DIR / f"{scope}.{lang}.md").read_bytes()
    return ConsentText(scope, TEXT_VERSION, lang, raw.decode("utf-8"), hashlib.sha256(raw).hexdigest())


def check_current(scope: str, text_version: str, text_sha256: str) -> None:
    current = consent_text(scope)
    if (text_version, text_sha256) != (current.version, current.sha256):
        raise ConsentTextMismatch(f"current {scope} text is {current.version} / {current.sha256[:12]}")
