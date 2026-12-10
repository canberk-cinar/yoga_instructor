"""Password hashing and JWT access / refresh tokens.

- bcrypt directly (passlib's bcrypt backend detection breaks with bcrypt >= 4.1); passwords are
  cut to bcrypt's 72-byte limit up front so long ones behave predictably. Hashing is CPU-bound
  (~0.2 s): the async helpers run it in a worker thread, off the event loop.
- PyJWT (maintained; the reference project uses python-jose). Typed tokens: an access token is
  never accepted where a refresh token is expected, and vice versa. Refresh tokens carry `jti`,
  the id of their `refresh_tokens` row (rotation / revocation).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Literal

import anyio.to_thread
import bcrypt
import jwt

from src.config import get_settings

_MAX_PASSWORD_BYTES = 72
TokenType = Literal["access", "refresh"]


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8")[:_MAX_PASSWORD_BYTES], bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8")[:_MAX_PASSWORD_BYTES], hashed.encode("utf-8"))


@lru_cache
def _dummy_hash() -> str:
    return hash_password("timing-equalizer")


async def hash_password_async(plain: str) -> str:
    return await anyio.to_thread.run_sync(hash_password, plain)


async def verify_password_async(plain: str, hashed: str | None) -> bool:
    """With hashed=None (unknown e-mail) a dummy hash is still checked, so the response time does
    not tell which e-mails are registered."""
    if hashed is None:
        await anyio.to_thread.run_sync(verify_password, plain, _dummy_hash())
        return False
    return await anyio.to_thread.run_sync(verify_password, plain, hashed)


def _encode(
    sub: uuid.UUID, token_type: TokenType, ttl: timedelta, jti: uuid.UUID | None = None, sid: uuid.UUID | None = None
) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload: dict = {"sub": str(sub), "type": token_type, "iat": now, "exp": now + ttl}
    if jti is not None:
        payload["jti"] = str(jti)
    if sid is not None:
        payload["sid"] = str(sid)
    return jwt.encode(payload, s.jwt_secret_key.get_secret_value(), algorithm=s.jwt_algorithm)


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID | None = None) -> str:
    """`session_id` (claim `sid`) is the login's refresh-token family: lets /me/sessions mark the
    current one and keep it on a password change."""
    return _encode(user_id, "access", timedelta(minutes=get_settings().access_token_minutes), sid=session_id)


def refresh_expiry() -> datetime:
    return datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days)


def create_refresh_token(user_id: uuid.UUID, jti: uuid.UUID, expires_at: datetime) -> str:
    return _encode(user_id, "refresh", expires_at - datetime.now(UTC), jti=jti)


def _decode(token: str, expected: TokenType) -> dict | None:
    s = get_settings()
    try:
        payload = jwt.decode(
            token,
            s.jwt_secret_key.get_secret_value(),
            algorithms=[s.jwt_algorithm],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError:
        return None
    return payload if payload.get("type") == expected else None


def decode_access_token(token: str) -> uuid.UUID | None:
    payload = _decode(token, "access")
    try:
        return uuid.UUID(payload["sub"]) if payload else None
    except ValueError:
        return None


def access_session_id(token: str) -> uuid.UUID | None:
    payload = _decode(token, "access")
    try:
        return uuid.UUID(payload["sid"]) if payload and payload.get("sid") else None
    except ValueError:
        return None


def decode_refresh_token(token: str) -> tuple[uuid.UUID, uuid.UUID] | None:
    """(user_id, jti) or None."""
    payload = _decode(token, "refresh")
    if not payload or not payload.get("jti"):
        return None
    try:
        return uuid.UUID(payload["sub"]), uuid.UUID(payload["jti"])
    except ValueError:
        return None
