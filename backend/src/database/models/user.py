"""End-user accounts and their refresh tokens (../../plan.md §8.8 user rights, skill security baseline)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base
from src.database.models.enums import Expertise, UserRole


class User(Base):
    """`admin` is only ever created by seed_admin.py — registration always makes a `member`."""

    __tablename__ = "users"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)  # stored lowercased
    display_name: Mapped[str | None] = mapped_column(String(80))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role_t"), server_default=UserRole.member.value)
    expertise: Mapped[Expertise | None] = mapped_column(Enum(Expertise, name="expertise_t"))  # reviewers only
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    # W10: the admin panel role (super / support / content / finance / hr) for role=admin users
    admin_role: Mapped[str | None] = mapped_column(String(12))
    terms_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the user deleted the account: archived (cannot sign in as such) until account_archive_days
    # pass, then erased for good. A sign-in inside the window restores the account.
    deletion_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RefreshToken(Base):
    """One row per issued refresh token; `token_id` is the JWT `jti`.

    `family_id` links every token descended from one login through rotations. A rotated-away
    token presented again means it was copied: the whole family is revoked."""

    __tablename__ = "refresh_tokens"

    token_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Shown in the session list (settings > security); the login's device, not a fingerprint.
    user_agent: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LLMRequestLog(Base):
    """One row per request to an LLM-backed endpoint (/chat, /answer): the per-user quota counts
    these over a rolling 24 h window (aware UTC timestamps; no local-midnight ambiguity)."""

    __tablename__ = "llm_request_logs"

    log_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
