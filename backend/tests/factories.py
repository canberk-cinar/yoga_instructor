"""Arrange users through db_services (the real write path) and hand back auth headers."""

from __future__ import annotations

import uuid

from src.auth.jwt import create_access_token, hash_password
from src.database.db import SessionLocal
from src.database.db_services import user as user_db
from src.database.models import Expertise, User, UserRole

PASSWORD = "correct horse battery"
_HASH = hash_password(PASSWORD)  # bcrypt once per test session, not per user


async def make_user(
    role: UserRole = UserRole.member, email: str | None = None, expertise: Expertise | None = None
) -> tuple[User, dict[str, str]]:
    async with SessionLocal() as db:
        user = await user_db.create(
            db, email=email or f"{uuid.uuid4().hex[:12]}@example.com", hashed_password=_HASH, role=role
        )
        if expertise is not None:  # reviewers: granted the way an admin would (PATCH /admin/users)
            user = await user_db.update_access(
                db, user.user_id, role=UserRole.reviewer, expertise=expertise, is_active=True
            )
    return user, {"Authorization": f"Bearer {create_access_token(user.user_id)}"}


async def make_reviewer(expertise: Expertise) -> tuple[User, dict[str, str]]:
    return await make_user(UserRole.member, expertise=expertise)


async def erase_archived(client, user_id: uuid.UUID, days: int = 31) -> int:
    """Pretend the deletion window is over (archived `days` ago) and run the purge the housekeeping runs."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from src.database.db_services import account as account_db

    async with SessionLocal() as db:
        await db.execute(
            update(User)
            .where(User.user_id == user_id)
            .values(deletion_requested_at=datetime.now(UTC) - timedelta(days=days))
        )
        await db.commit()
    state = client._transport.app.state
    return await account_db.purge_archived(state.agent, state.storage)
