"""Authentication dependencies. There are no user accounts yet: every route is admin-only,
guarded by a shared token (X-Admin-Token). `user_id` in chat is a pseudonymous id the
admin client supplies — end-user authentication is an open item."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from src.config import Settings, get_settings


async def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_admin_token: Annotated[str | None, Header()] = None,
) -> None:
    expected = settings.admin_token.get_secret_value()
    if x_admin_token is None or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or invalid admin token")
