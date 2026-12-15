"""Registration, login, token refresh (rotation), logout, e-mail verification and password reset.
Rate-limited per IP.

Two ways to carry the refresh token:
- body (default; mobile keeps it in secure storage), or
- an httpOnly cookie, for browsers: send the header `X-Auth-Transport: cookie`. The token is then left
  out of the JSON body, so page scripts never see it. The custom header also forces a CORS preflight,
  which with exact CORS origins and SameSite=Strict keeps the cookie endpoints safe from CSRF.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Cookie, Header, Request, Response, status

from src.auth.dependencies import CurrentUser
from src.auth.jwt import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    hash_password_async,
    refresh_expiry,
    verify_password_async,
)
from src.config import get_settings
from src.database.db_services import auth_code as code_db
from src.database.db_services import profile as profile_db
from src.database.db_services import refresh_token as token_db
from src.database.db_services import user as user_db
from src.database.models import User
from src.routes.deps import DbDep, MailerDep, rate_limit
from src.schemas.auth import (
    ForgotPasswordIn,
    LoginIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
    VerifyEmailIn,
)
from src.services.mail import reset_password_mail, verify_email_mail
from src.shared.errors import AuthError, QuotaExceededError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

TransportHeader = Annotated[str | None, Header(alias="X-Auth-Transport", include_in_schema=True)]
COOKIE_PATH = "/api/v1/auth"
COOKIE_NAME = "forma_refresh"


def _uses_cookie(transport: str | None) -> bool:
    return (transport or "").lower() == "cookie"


def _set_refresh_cookie(response: Response, token: str, max_age: int) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max_age,
        path=COOKIE_PATH,  # sent only to the auth endpoints, never to the rest of the API
        httponly=True,
        secure=s.refresh_cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(
        COOKIE_NAME, path=COOKIE_PATH, httponly=True, secure=s.refresh_cookie_secure, samesite="strict"
    )


def _token_out(
    user_id: uuid.UUID, jti: uuid.UUID, family_id: uuid.UUID, expires_at, response: Response, cookie: bool
) -> TokenOut:
    refresh = create_refresh_token(user_id, jti, expires_at)
    if cookie:
        _set_refresh_cookie(response, refresh, get_settings().refresh_token_days * 86400)
    return TokenOut(
        access_token=create_access_token(user_id, family_id),
        refresh_token=None if cookie else refresh,
        expires_in=get_settings().access_token_minutes * 60,
    )


async def _tokens_for(db, user: User, request: Request, response: Response, cookie: bool) -> TokenOut:
    """A fresh login: a new refresh-token family."""
    jti, expires_at = uuid.uuid4(), refresh_expiry()
    await token_db.issue(
        db, user_id=user.user_id, token_id=jti, expires_at=expires_at, user_agent=request.headers.get("user-agent")
    )
    return _token_out(user.user_id, jti, jti, expires_at, response, cookie)


async def _send_verification(db, mailer, user: User) -> None:
    minutes = get_settings().verify_code_minutes
    code = code_db.new_verification_code()
    await code_db.issue(db, user.user_id, code_db.VERIFY_EMAIL, code, ttl=timedelta(minutes=minutes))
    await mailer.send(verify_email_mail(user.email, code, minutes))


def _presented_refresh(payload: RefreshIn | None, cookie_value: str | None) -> str | None:
    return payload.refresh_token if payload is not None else cookie_value


RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE_NAME, include_in_schema=False)]


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[rate_limit("register", "5/minute")],
)
async def register(
    request: Request,
    response: Response,
    db: DbDep,
    mailer: MailerDep,
    payload: RegisterIn,
    transport: TransportHeader = None,
) -> TokenOut:
    """Always creates a `member` (admins come from seed_admin.py). Duplicate e-mail -> 409.
    Sends a 6-digit verification code; the client shows the verify step next."""
    user = await user_db.create(
        db,
        email=payload.email,
        hashed_password=await hash_password_async(payload.password),
        display_name=payload.display_name,
    )
    await profile_db.update(
        db, user.user_id, {"signup_intent": payload.signup_intent, "marketing_opt_in": payload.marketing_opt_in}
    )
    await _send_verification(db, mailer, user)
    return await _tokens_for(db, user, request, response, _uses_cookie(transport))


@router.post("/login", response_model=TokenOut, dependencies=[rate_limit("login", "10/minute")])
async def login(
    request: Request, response: Response, db: DbDep, payload: LoginIn, transport: TransportHeader = None
) -> TokenOut:
    user = await user_db.get_by_email(db, payload.email)
    ok = await verify_password_async(payload.password, user.hashed_password if user else None)
    if user is None or not ok or not user.is_active:
        raise AuthError("Invalid e-mail or password")  # same answer for every case
    requested = user.deletion_requested_at
    restored = requested is not None
    if requested is not None:
        if requested <= datetime.now(UTC) - timedelta(days=get_settings().account_archive_days):
            raise AuthError("Invalid e-mail or password")  # window over; the next purge erases it
        await user_db.restore(db, user)
    await user_db.mark_login(db, user)
    out = await _tokens_for(db, user, request, response, _uses_cookie(transport))
    out.restored = restored
    return out


@router.post("/refresh", response_model=TokenOut, dependencies=[rate_limit("refresh", "30/minute")])
async def refresh(
    response: Response,
    db: DbDep,
    payload: RefreshIn | None = None,
    transport: TransportHeader = None,
    cookie_token: RefreshCookie = None,
) -> TokenOut:
    """Rotation: the presented token is consumed and a new pair is issued in the same family.
    A token that was already rotated away revokes the whole family (it was copied).
    The token comes from the body, or from the cookie when X-Auth-Transport is `cookie`."""
    cookie = _uses_cookie(transport)
    presented = _presented_refresh(payload, cookie_token if cookie else None)
    decoded = decode_refresh_token(presented) if presented else None
    if decoded is None:
        if cookie:
            _clear_refresh_cookie(response)
        raise AuthError("Invalid or expired token")
    user_id, jti = decoded
    user = await user_db.get_by_id(db, user_id)
    if user is None or not user.is_active:
        raise AuthError("Invalid or expired token")
    new_jti, expires_at = uuid.uuid4(), refresh_expiry()
    new = await token_db.rotate(db, user_id=user_id, token_id=jti, new_token_id=new_jti, expires_at=expires_at)
    return _token_out(user_id, new_jti, new.family_id, expires_at, response, cookie)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    db: DbDep,
    payload: RefreshIn | None = None,
    transport: TransportHeader = None,
    cookie_token: RefreshCookie = None,
) -> None:
    """Ends this login (its refresh-token family). Access tokens expire on their own (15 min)."""
    cookie = _uses_cookie(transport)
    presented = _presented_refresh(payload, cookie_token if cookie else None)
    decoded = decode_refresh_token(presented) if presented else None
    if decoded is not None:
        await token_db.revoke(db, user_id=decoded[0], token_id=decoded[1])
    if cookie:
        _clear_refresh_cookie(response)


@router.post("/verify-email", response_model=UserOut, dependencies=[rate_limit("verify", "10/minute")])
async def verify_email(user: CurrentUser, db: DbDep, payload: VerifyEmailIn) -> UserOut:
    """Checks the 6-digit code sent at registration (5 wrong tries, then ask for a new code)."""
    if user.email_verified_at is None:
        await code_db.check_code(db, user.user_id, code_db.VERIFY_EMAIL, payload.code)
        await user_db.mark_email_verified(db, user)
    return UserOut.model_validate(user)


@router.post(
    "/verify-email/resend", status_code=status.HTTP_202_ACCEPTED, dependencies=[rate_limit("verify-resend", "3/minute")]
)
async def resend_verification(user: CurrentUser, db: DbDep, mailer: MailerDep) -> None:
    """A new code replaces the old one; at most one per minute (429)."""
    if user.email_verified_at is None:
        await _send_verification(db, mailer, user)


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED, dependencies=[rate_limit("forgot", "5/minute")])
async def forgot_password(db: DbDep, mailer: MailerDep, tasks: BackgroundTasks, payload: ForgotPasswordIn) -> None:
    """Always 202, whether or not the e-mail has an account (no account enumeration). The mail goes out after
    the response, so a slow SMTP server cannot tell an existing account from an unknown one."""
    user = await user_db.get_by_email(db, payload.email)
    if user is None or not user.is_active:
        return
    s = get_settings()
    token = code_db.new_reset_token()
    try:
        await code_db.issue(
            db, user.user_id, code_db.RESET_PASSWORD, token, ttl=timedelta(minutes=s.reset_link_minutes)
        )
    except QuotaExceededError:
        return  # a link went out less than a minute ago; answer the same way
    link = f"{s.app_base_url.rstrip('/')}/reset-password?token={quote(token)}"
    tasks.add_task(mailer.send, reset_password_mail(user.email, link, s.reset_link_minutes))


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT, dependencies=[rate_limit("reset", "10/minute")])
async def reset_password(db: DbDep, payload: ResetPasswordIn) -> None:
    """Sets the new password and signs out every session of the account (all refresh tokens)."""
    user_id = await code_db.consume_token(db, code_db.RESET_PASSWORD, payload.token)
    await user_db.set_password(db, user_id, await hash_password_async(payload.password))
