"""Per-IP rate limits (slowapi) for the endpoints most exposed to scripted abuse: register, login,
refresh and the LLM-backed ones. A separate concern from the per-user daily LLM quota
(db_services/llm_usage.py): this slows a script down, the quota caps cost per account.

Storage from settings (memory:// by default: per process — this app runs one worker). If the
storage is unreachable the limiter degrades to in-memory instead of failing the request.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config import get_settings

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=get_settings().rate_limit_storage_uri,
    in_memory_fallback_enabled=True,
    swallow_errors=True,
    enabled=get_settings().rate_limit_enabled,
)
