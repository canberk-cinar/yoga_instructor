"""The user's profile (onboarding answers, preferences). Pain areas are health data: see `update`."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db_services import consent as consent_db
from src.database.models import UserProfile
from src.shared.catalog import DEFAULT_NOTIFICATIONS, LOCKED_NOTIFICATIONS
from src.shared.errors import ConflictError


class HealthConsentRequired(ConflictError):
    """Pain areas were sent without an active health_data consent."""


async def get_or_create(db: AsyncSession, user_id: uuid.UUID) -> UserProfile:
    """Commits when the row is created."""
    await db.execute(insert(UserProfile).values(user_id=user_id).on_conflict_do_nothing(index_elements=["user_id"]))
    await db.commit()
    row = await db.get(UserProfile, user_id, populate_existing=True)
    assert row is not None
    return row


async def update(db: AsyncSession, user_id: uuid.UUID, changes: dict[str, Any]) -> UserProfile:
    """Apply validated changes. Pain areas need the health_data consent (fail closed, 409).
    Locked notification switches stay on whatever the client sends. Commits."""
    if changes.get("pain_areas") and not await consent_db.has_scope(db, user_id, "health_data"):
        raise HealthConsentRequired("Pain areas are health data: give the health-data consent first.")
    row = await get_or_create(db, user_id)
    if "notifications" in changes:
        merged = {**DEFAULT_NOTIFICATIONS, **(row.notifications or {}), **changes["notifications"]}
        merged.update({f"{t}|{c}": True for t, c in LOCKED_NOTIFICATIONS})
        changes = {**changes, "notifications": merged}
    for key, value in changes.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return row


async def complete_onboarding(db: AsyncSession, user_id: uuid.UUID) -> UserProfile:
    row = await get_or_create(db, user_id)
    row.onboarding_completed_at = row.onboarding_completed_at or datetime.now(UTC)
    await db.commit()
    await db.refresh(row)
    return row
