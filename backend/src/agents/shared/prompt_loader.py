"""Loads each agent's prompts and texts from its own `static/` directory.

    <agent>/static/common.json   language-independent entries (e.g. English LLM system prompts)
    <agent>/static/{tr,en}.json  user-facing texts per language

The language file is merged over common.json; a missing language falls back to tr.json.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

FALLBACK_LANG = "tr"


@lru_cache(maxsize=64)
def load_prompts(agent_dir: str, lang: str = FALLBACK_LANG) -> dict:
    static = Path(agent_dir) / "static"
    common = static / "common.json"
    target = static / f"{lang}.json"
    if not target.exists():
        target = static / f"{FALLBACK_LANG}.json"
    out = json.loads(common.read_text(encoding="utf-8")) if common.exists() else {}
    if target.exists():
        out |= json.loads(target.read_text(encoding="utf-8"))
    return out


def get_agent_dir(anchor_file: str) -> str:
    """The directory of the calling agent's `__file__`."""
    return str(Path(anchor_file).parent)
