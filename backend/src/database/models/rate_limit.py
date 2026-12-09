"""Fixed-window counters for the per-client request limits (survive restarts, shared by workers)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base


class RateLimitHit(Base):
    """One row per (bucket, window). `bucket` is "<limit name>:<keyed hash of the client address>":
    the address itself is never stored. Rows are only useful for one window and are purged."""

    __tablename__ = "rate_limit_hits"

    bucket: Mapped[str] = mapped_column(String(96), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True, index=True)
    hits: Mapped[int] = mapped_column(Integer)
