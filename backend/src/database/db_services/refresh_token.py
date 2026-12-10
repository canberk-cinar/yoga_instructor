"""Refresh tokens: issue, rotate (one locked transaction), revoke, purge.

Rotation is a single function with one commit and a row lock: two concurrent /refresh calls with
the same token cannot both succeed (the second sees it revoked and kills the family)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import CursorResult, delete, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db import SessionLocal
from src.database.models import RefreshToken
from src.shared.errors import AuthError


class TokenReuseError(AuthError):
    """A rotated-away token came back: treated as stolen, the whole login family is revoked."""


async def issue(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    token_id: uuid.UUID,
    expires_at: datetime,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
) -> RefreshToken:
    """New login: family_id = token_id (root of a new family). Commits."""
    row = RefreshToken(
        token_id=token_id,
        user_id=user_id,
        family_id=family_id or token_id,
        expires_at=expires_at,
        user_agent=(user_agent or "")[:200] or None,
    )
    db.add(row)
    await db.commit()
    return row


async def _revoke_family(db: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def rotate(
    db: AsyncSession, *, user_id: uuid.UUID, token_id: uuid.UUID, new_token_id: uuid.UUID, expires_at: datetime
) -> RefreshToken:
    """Consume `token_id`, issue `new_token_id` in the same family. Raises AuthError /
    TokenReuseError (after revoking the family, committed). Commits."""
    now = datetime.now(UTC)
    row = await db.scalar(select(RefreshToken).where(RefreshToken.token_id == token_id).with_for_update())
    if row is None or row.user_id != user_id:
        raise AuthError("Invalid or expired token")
    if row.revoked_at is not None:
        await _revoke_family(db, row.family_id, now)
        await db.commit()
        raise TokenReuseError("This session has ended. Please log in again.")
    if row.expires_at <= now:
        raise AuthError("Invalid or expired token")
    row.revoked_at = now
    new = RefreshToken(
        token_id=new_token_id,
        user_id=user_id,
        family_id=row.family_id,
        expires_at=expires_at,
        user_agent=row.user_agent,
    )
    db.add(new)
    await db.commit()
    return new


async def revoke(db: AsyncSession, *, user_id: uuid.UUID, token_id: uuid.UUID) -> None:
    """Logout: revoke this token's family (every token of that login). Commits."""
    row = await db.get(RefreshToken, token_id)
    if row is not None and row.user_id == user_id:
        await _revoke_family(db, row.family_id, datetime.now(UTC))
    await db.commit()


async def family_of(db: AsyncSession, token_id: uuid.UUID) -> uuid.UUID | None:
    row = await db.get(RefreshToken, token_id)
    return row.family_id if row else None


async def active_sessions(db: AsyncSession, user_id: uuid.UUID) -> list[RefreshToken]:
    """One row per live login (family): its newest unrevoked, unexpired token, newest first."""
    rows = (
        await db.scalars(
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > datetime.now(UTC),
            )
            .order_by(RefreshToken.family_id, RefreshToken.created_at.desc())
            .ext(distinct_on(RefreshToken.family_id))
        )
    ).all()
    return sorted(rows, key=lambda r: r.created_at, reverse=True)


async def revoke_family(db: AsyncSession, *, user_id: uuid.UUID, family_id: uuid.UUID) -> bool:
    """Sign one login out (settings > sessions). Only the user's own families. Commits."""
    result = await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
    return (cast(CursorResult, result).rowcount or 0) > 0


async def purge_expired() -> int:
    """Background-job body: delete expired rows (not an audit log). Owns its session."""
    async with SessionLocal() as db:
        result = await db.execute(delete(RefreshToken).where(RefreshToken.expires_at < datetime.now(UTC)))
        await db.commit()
        return cast(CursorResult, result).rowcount or 0
