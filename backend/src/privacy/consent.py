"""Consent texts and consent records (../../plan.md §8.8).

A user's health text may be processed and (pseudonymized) sent to the LLM only when BOTH
scopes are granted: `health_data` (KVKK m.6) and `cross_border_llm` (KVKK m.9).
A grant must name the exact text version the user saw; its sha256 is stored with the
grant, so later edits to the text cannot change what was consented to.

The texts in seeds/consent/ are DRAFTS pending legal review.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import ChatThread, Consent

CONSENT_DIR = Path(__file__).resolve().parents[2] / "seeds" / "consent"
SCOPES = ("health_data", "cross_border_llm")
TEXT_VERSION = "2026-12-01-draft"


@dataclass(frozen=True, slots=True)
class ConsentText:
    scope: str
    version: str
    lang: str
    text: str
    sha256: str


def consent_text(scope: str, lang: str = "tr") -> ConsentText:
    if scope not in SCOPES:
        raise KeyError(scope)
    raw = (CONSENT_DIR / f"{scope}.{lang}.md").read_bytes()
    return ConsentText(scope, TEXT_VERSION, lang, raw.decode("utf-8"), hashlib.sha256(raw).hexdigest())


class ConsentTextMismatch(ValueError):
    """The client did not show the current text (wrong version or hash)."""


async def grant(session: AsyncSession, user_id: uuid.UUID, scope: str, text_version: str, text_sha256: str,
                meta: dict | None = None) -> Consent:
    current = consent_text(scope)
    if (text_version, text_sha256) != (current.version, current.sha256):
        raise ConsentTextMismatch(f"current {scope} text is {current.version} / {current.sha256[:12]}")
    row = Consent(user_id=user_id, scope=scope, text_version=text_version, text_sha256=text_sha256,
                  granted=True, session_meta=meta or {})
    session.add(row)
    await session.flush()
    return row


async def withdraw(session: AsyncSession, user_id: uuid.UUID, scope: str) -> int:
    result = await session.execute(
        update(Consent)
        .where(Consent.user_id == user_id, Consent.scope == scope, Consent.granted, Consent.withdrawn_at.is_(None))
        .values(withdrawn_at=datetime.now(UTC))
    )
    return result.rowcount or 0


async def active_scopes(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Consent]:
    rows = (await session.scalars(
        select(Consent)
        .where(Consent.user_id == user_id, Consent.granted, Consent.withdrawn_at.is_(None))
        .order_by(Consent.granted_at)
    )).all()
    return {r.scope: r for r in rows}  # latest per scope wins


async def has_health_consent(session: AsyncSession, user_id: uuid.UUID | None) -> bool:
    if user_id is None:
        return False
    return set(SCOPES) <= set(await active_scopes(session, user_id))


# --- thread ownership --------------------------------------------------------


async def touch_thread(session: AsyncSession, thread_id: str, user_id: uuid.UUID | None) -> None:
    stmt = insert(ChatThread).values(thread_id=thread_id, user_id=user_id)
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[ChatThread.thread_id], set_={"last_seen_at": datetime.now(UTC)}
    ))


async def thread_owner(session: AsyncSession, thread_id: str) -> tuple[bool, uuid.UUID | None]:
    """(exists, owner)."""
    row = await session.get(ChatThread, thread_id)
    return (row is not None, row.user_id if row else None)


async def threads_of(session: AsyncSession, user_id: uuid.UUID) -> list[str]:
    return list((await session.scalars(select(ChatThread.thread_id).where(ChatThread.user_id == user_id))).all())


async def forget_threads(session: AsyncSession, thread_ids: list[str]) -> None:
    if thread_ids:
        await session.execute(delete(ChatThread).where(ChatThread.thread_id.in_(thread_ids)))
