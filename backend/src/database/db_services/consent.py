"""Consent records (../../plan.md §8.8): append-only, withdrawal fills `withdrawn_at`.

Health text may be processed only when BOTH scopes are active (constants.CONSENT_SCOPES).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy import delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import BodyMetric, Consent, ProgressPhoto, UserProfile
from src.services.privacy.consent_texts import check_current
from src.shared.constants import CONSENT_SCOPES


async def grant(
    db: AsyncSession, user_id: uuid.UUID, scope: str, text_version: str, text_sha256: str, meta: dict | None = None
) -> Consent:
    """Raises ConsentTextMismatch when the text is not the current one. Commits."""
    check_current(scope, text_version, text_sha256)
    row = Consent(
        user_id=user_id,
        scope=scope,
        text_version=text_version,
        text_sha256=text_sha256,
        granted=True,
        session_meta=meta or {},
    )
    db.add(row)
    await db.commit()
    return row


async def withdraw(db: AsyncSession, user_id: uuid.UUID, scope: str) -> int:
    """Marks the active grants of `scope` withdrawn. Withdrawing health_data also erases, in the same
    transaction, the profile's pain areas, body measurements and photo records (the caller deletes
    the photo files). Commits; returns how many."""
    result = await db.execute(
        update(Consent)
        .where(Consent.user_id == user_id, Consent.scope == scope, Consent.granted, Consent.withdrawn_at.is_(None))
        .values(withdrawn_at=datetime.now(UTC))
    )
    if scope == "health_data":
        await db.execute(update(UserProfile).where(UserProfile.user_id == user_id).values(pain_areas=[]))
        await db.execute(sql_delete(BodyMetric).where(BodyMetric.user_id == user_id))
        await db.execute(sql_delete(ProgressPhoto).where(ProgressPhoto.user_id == user_id))
    await db.commit()
    return cast(CursorResult, result).rowcount or 0


async def active_scopes(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Consent]:
    rows = (
        await db.scalars(
            select(Consent)
            .where(Consent.user_id == user_id, Consent.granted, Consent.withdrawn_at.is_(None))
            .order_by(Consent.granted_at)
        )
    ).all()
    return {r.scope: r for r in rows}  # latest per scope wins


async def has_scope(db: AsyncSession, user_id: uuid.UUID, scope: str) -> bool:
    return scope in await active_scopes(db, user_id)


async def history(db: AsyncSession, user_id: uuid.UUID, limit: int = 50) -> list[Consent]:
    """Every grant, newest first (granted_at; withdrawn_at when withdrawn): the user's audit view."""
    return list(
        (
            await db.scalars(
                select(Consent).where(Consent.user_id == user_id).order_by(Consent.granted_at.desc()).limit(limit)
            )
        ).all()
    )


async def has_health_consent(db: AsyncSession, user_id: uuid.UUID | None) -> bool:
    if user_id is None:
        return False
    return set(CONSENT_SCOPES) <= set(await active_scopes(db, user_id))
