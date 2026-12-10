"""One-time e-mail secrets: 6-digit verification codes and password-reset tokens (hashes only).

A new secret of the same purpose replaces the previous one (one live code per user and purpose).
Verification codes allow MAX_ATTEMPTS wrong guesses; then a new code must be requested."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import AuthCode
from src.shared.errors import InvalidRequestError, QuotaExceededError

VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"
MAX_ATTEMPTS = 5
RESEND_AFTER = timedelta(seconds=60)


class InvalidCodeError(InvalidRequestError):
    """Wrong, expired or used-up code / token (one message for all: no oracle)."""


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def new_verification_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def new_reset_token() -> str:
    return secrets.token_urlsafe(32)


async def issue(db: AsyncSession, user_id: uuid.UUID, purpose: str, secret: str, ttl: timedelta) -> None:
    """Store (the hash of) `secret`, replacing any earlier one. Too soon after the last -> 429. Commits."""
    now = datetime.now(UTC)
    last = await db.scalar(select(AuthCode.created_at).where(AuthCode.user_id == user_id, AuthCode.purpose == purpose))
    if last is not None and now - last < RESEND_AFTER:
        raise QuotaExceededError("A code was sent less than a minute ago. Please wait before asking again.")
    stmt = insert(AuthCode).values(
        user_id=user_id, purpose=purpose, secret_sha256=_hash(secret), attempts=0, expires_at=now + ttl, created_at=now
    )
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[AuthCode.user_id, AuthCode.purpose],
            set_={
                "secret_sha256": stmt.excluded.secret_sha256,
                "attempts": 0,
                "expires_at": stmt.excluded.expires_at,
                "created_at": stmt.excluded.created_at,
            },
        )
    )
    await db.commit()


async def check_code(db: AsyncSession, user_id: uuid.UUID, purpose: str, code: str) -> None:
    """Consume a matching, live code. Otherwise count the attempt and raise InvalidCodeError. Commits."""
    row = await db.scalar(
        select(AuthCode).where(AuthCode.user_id == user_id, AuthCode.purpose == purpose).with_for_update()
    )
    if row is None or row.expires_at <= datetime.now(UTC) or row.attempts >= MAX_ATTEMPTS:
        await db.rollback()
        raise InvalidCodeError("The code is wrong or has expired. Ask for a new one.")
    if not secrets.compare_digest(row.secret_sha256, _hash(code)):
        row.attempts += 1
        left = MAX_ATTEMPTS - row.attempts
        await db.commit()
        raise InvalidCodeError(
            f"The code is wrong. Attempts left: {left}." if left else "Too many attempts. Ask for a new code."
        )
    await db.delete(row)
    await db.commit()


async def consume_token(db: AsyncSession, purpose: str, token: str) -> uuid.UUID:
    """Look a long token up by its hash, delete it, return its user. Invalid -> InvalidCodeError. Commits."""
    row = await db.scalar(
        select(AuthCode).where(AuthCode.purpose == purpose, AuthCode.secret_sha256 == _hash(token)).with_for_update()
    )
    if row is None or row.expires_at <= datetime.now(UTC):
        await db.rollback()
        raise InvalidCodeError("This link is invalid or has expired. Ask for a new one.")
    user_id = row.user_id
    await db.delete(row)
    await db.commit()
    return user_id


async def purge_expired(db: AsyncSession) -> int:
    """Housekeeping. Commits."""
    result = await db.execute(
        delete(AuthCode).where(AuthCode.expires_at < datetime.now(UTC)).returning(AuthCode.code_id)
    )
    count = len(result.all())
    await db.commit()
    return count
