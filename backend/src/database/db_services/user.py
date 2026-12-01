"""Users: lookup, registration, login stamp, deletion."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import User, UserRole
from src.shared.errors import ConflictError


class EmailTakenError(ConflictError):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.get(User, user_id)


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == normalize_email(email)))


async def create(db: AsyncSession, *, email: str, hashed_password: str, role: UserRole = UserRole.member) -> User:
    """Raises EmailTakenError. The unique index decides (no check-then-insert race). Commits."""
    stmt = (
        insert(User)
        .values(
            user_id=uuid.uuid4(),
            email=normalize_email(email),
            hashed_password=hashed_password,
            role=role,
            terms_accepted_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User.user_id)
    )
    user_id = await db.scalar(stmt)
    if user_id is None:
        await db.rollback()
        raise EmailTakenError("This e-mail is already registered")
    await db.commit()
    user = await db.get(User, user_id)
    assert user is not None
    return user


async def mark_login(db: AsyncSession, user: User) -> None:
    user.last_login_at = datetime.now(UTC)
    await db.commit()


async def delete_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Deletes the account; consents, chat-thread rows, refresh tokens and request logs go with it
    (ON DELETE CASCADE). Checkpoints are erased by the caller first (they are not in this schema).
    Commits."""
    await db.execute(delete(User).where(User.user_id == user_id))
    await db.commit()
