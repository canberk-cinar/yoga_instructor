"""Arrange users through db_services (the real write path) and hand back auth headers."""

from __future__ import annotations

import uuid

from src.auth.jwt import create_access_token, hash_password
from src.database.db import SessionLocal
from src.database.db_services import user as user_db
from src.database.models import User, UserRole

PASSWORD = "correct horse battery"
_HASH = hash_password(PASSWORD)  # bcrypt once per test session, not per user


async def make_user(role: UserRole = UserRole.member, email: str | None = None) -> tuple[User, dict[str, str]]:
    async with SessionLocal() as db:
        user = await user_db.create(
            db, email=email or f"{uuid.uuid4().hex[:12]}@example.com", hashed_password=_HASH, role=role
        )
    return user, {"Authorization": f"Bearer {create_access_token(user.user_id)}"}
