"""Registration, login, token refresh (rotation) and logout. Rate-limited per IP."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, status

from src.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    hash_password_async,
    refresh_expiry,
    verify_password_async,
)
from src.config import get_settings
from src.database.db_services import refresh_token as token_db
from src.database.db_services import user as user_db
from src.database.models import User
from src.routes.deps import DbDep
from src.schemas.auth import LoginIn, RefreshIn, RegisterIn, TokenOut
from src.services.rate_limit import limiter
from src.shared.errors import AuthError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


async def _tokens_for(db, user: User) -> TokenOut:
    """A fresh login: a new refresh-token family."""
    jti, expires_at = uuid.uuid4(), refresh_expiry()
    await token_db.issue(db, user_id=user.user_id, token_id=jti, expires_at=expires_at)
    return _token_out(user.user_id, jti, expires_at)


def _token_out(user_id: uuid.UUID, jti: uuid.UUID, expires_at) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(user_id),
        refresh_token=create_refresh_token(user_id, jti, expires_at),
        expires_in=get_settings().access_token_minutes * 60,
    )


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(request: Request, db: DbDep, payload: RegisterIn) -> TokenOut:
    """Always creates a `member` (admins come from seed_admin.py). Duplicate e-mail -> 409."""
    user = await user_db.create(db, email=payload.email, hashed_password=await hash_password_async(payload.password))
    return await _tokens_for(db, user)


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
async def login(request: Request, db: DbDep, payload: LoginIn) -> TokenOut:
    user = await user_db.get_by_email(db, payload.email)
    ok = await verify_password_async(payload.password, user.hashed_password if user else None)
    if user is None or not ok or not user.is_active:
        raise AuthError("Invalid e-mail or password")  # same answer for every case
    await user_db.mark_login(db, user)
    return await _tokens_for(db, user)


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("30/minute")
async def refresh(request: Request, db: DbDep, payload: RefreshIn) -> TokenOut:
    """Rotation: the presented token is consumed and a new pair is issued in the same family.
    A token that was already rotated away revokes the whole family (it was copied)."""
    decoded = decode_refresh_token(payload.refresh_token)
    if decoded is None:
        raise AuthError("Invalid or expired token")
    user_id, jti = decoded
    user = await user_db.get_by_id(db, user_id)
    if user is None or not user.is_active:
        raise AuthError("Invalid or expired token")
    new_jti, expires_at = uuid.uuid4(), refresh_expiry()
    await token_db.rotate(db, user_id=user_id, token_id=jti, new_token_id=new_jti, expires_at=expires_at)
    return _token_out(user_id, new_jti, expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(db: DbDep, payload: RefreshIn) -> None:
    """Ends this login (its refresh-token family). Access tokens expire on their own (15 min)."""
    decoded = decode_refresh_token(payload.refresh_token)
    if decoded is not None:
        await token_db.revoke(db, user_id=decoded[0], token_id=decoded[1])
