"""Users: lookup, registration, login stamp, role / expertise changes, deletion."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Expertise, RefreshToken, User, UserRole
from src.services.review_policy import check_access_change
from src.shared.errors import ConflictError, NotFoundError


class EmailTakenError(ConflictError):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.get(User, user_id)


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == normalize_email(email)))


async def create(
    db: AsyncSession,
    *,
    email: str,
    hashed_password: str,
    role: UserRole = UserRole.member,
    display_name: str | None = None,
) -> User:
    """Raises EmailTakenError. The unique index decides (no check-then-insert race). Commits."""
    stmt = (
        insert(User)
        .values(
            user_id=uuid.uuid4(),
            email=normalize_email(email),
            hashed_password=hashed_password,
            role=role,
            display_name=display_name,
            admin_role="super" if role == UserRole.admin else None,  # seed_admin.py makes super admins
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


async def mark_email_verified(db: AsyncSession, user: User) -> None:
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    await db.commit()


async def set_display_name(db: AsyncSession, user: User, name: str | None) -> None:
    user.display_name = name
    await db.commit()


async def set_password(
    db: AsyncSession, user_id: uuid.UUID, hashed_password: str, *, keep_family: uuid.UUID | None = None
) -> None:
    """New password; the user's refresh tokens are revoked in the same transaction (all of them, or
    all but the login `keep_family` the change was made from). Commits."""
    user = await db.get(User, user_id)
    if user is None:
        return
    user.hashed_password = hashed_password
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.family_id != keep_family if keep_family else true(),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


async def mark_login(db: AsyncSession, user: User) -> None:
    user.last_login_at = datetime.now(UTC)
    await db.commit()


async def delete_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Deletes the account; consents, chat-thread rows, refresh tokens and request logs go with it
    (ON DELETE CASCADE). Checkpoints are erased by the caller first (they are not in this schema).
    Commits."""
    await db.execute(delete(User).where(User.user_id == user_id))
    await db.commit()


async def archive(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """Starts the deletion window and signs every session out. Commits."""
    await db.execute(update(User).where(User.user_id == user_id).values(deletion_requested_at=now))
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await db.commit()


async def restore(db: AsyncSession, user: User) -> None:
    user.deletion_requested_at = None
    await db.commit()


async def due_for_erasure(db: AsyncSession, cutoff: datetime) -> list[uuid.UUID]:
    """Accounts archived before `cutoff`."""
    rows = await db.scalars(select(User.user_id).where(User.deletion_requested_at < cutoff))
    return list(rows.all())


async def list_users(db: AsyncSession, *, role: UserRole | None, offset: int, limit: int) -> tuple[list[User], int]:
    base = select(User)
    if role is not None:
        base = base.where(User.role == role)
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await db.scalars(base.order_by(User.created_at).offset(offset).limit(limit))).all()
    return list(rows), total


async def update_access(
    db: AsyncSession, user_id: uuid.UUID, *, role: UserRole, expertise: Expertise | None, is_active: bool
) -> User:
    """Role, expertise and active flag in one write (services/review_policy.check_access_change;
    the policy is checked here against the locked row, so two concurrent changes cannot race). Commits."""
    user = await db.scalar(select(User).where(User.user_id == user_id).with_for_update())
    if user is None:
        raise NotFoundError(f"User {user_id} not found")
    check_access_change(user, role, expertise)
    user.role, user.expertise, user.is_active = role, expertise, is_active
    await db.commit()
    return user
