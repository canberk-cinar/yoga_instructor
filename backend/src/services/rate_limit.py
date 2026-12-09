"""Per-client request limits for the endpoints most exposed to scripted abuse: register, login,
refresh and the LLM-backed ones. A separate concern from the per-user daily LLM quota
(db_services/llm_usage.py): this slows a script down, the quota caps cost per account.

Pure helpers only; the counters live in Postgres (db_services/rate_limit.py) so the limits
survive a restart and hold across workers, with no extra infrastructure. Fixed windows: a client
can burst up to twice the limit across a window boundary, which is fine for abuse control.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from datetime import UTC, datetime

_UNITS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
_SPEC = re.compile(r"^\s*(\d+)\s*/\s*(second|minute|hour|day)s?\s*$")


@dataclass(frozen=True, slots=True)
class Limit:
    hits: int
    seconds: int

    @classmethod
    def parse(cls, spec: str) -> Limit:
        """'5/minute' -> Limit(5, 60)."""
        match = _SPEC.match(spec)
        if match is None or int(match[1]) < 1:
            raise ValueError(f"bad rate limit {spec!r}: expected '<n>/<second|minute|hour|day>'")
        return cls(int(match[1]), _UNITS[match[2]])

    def window_start(self, now: datetime) -> datetime:
        epoch = int(now.timestamp())
        return datetime.fromtimestamp(epoch - epoch % self.seconds, UTC)

    def retry_after(self, now: datetime) -> int:
        return max(1, int(self.window_start(now).timestamp()) + self.seconds - int(now.timestamp()))


def bucket_for(name: str, address: str, secret: str) -> str:
    """'<name>:<keyed hash>': the address is not recoverable from the database."""
    digest = hmac.new(secret.encode(), address.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{name}:{digest}"
