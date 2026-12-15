"""FastAPI auth dependencies: `get_current_user`, `require_role`, `require_admin`.

Bearer access tokens (Authorization: Bearer <jwt>). Like every non-db_services module, this file
only calls db_services accessors; it never calls methods on the session. `admin` accounts exist
only through seed_admin.py.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.jwt import decode_access_token
from src.database.db import get_db
from src.database.db_services import user as user_db
from src.database.models import User, UserRole

bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"}
    )
    user_id = decode_access_token(creds.credentials) if creds else None
    user = await user_db.get_by_id(db, user_id) if user_id else None
    if user is None or not user.is_active or user.deletion_requested_at is not None:
        raise unauthorized
    return user


def require_role(*roles: UserRole):
    async def _check(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed")
        return user

    return _check


async def _require_super(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Platform operations (content, RAG, monitoring, consent admin): super admins only. The panel's
    finer permissions are checked by `routes.deps.require_perm`."""
    if user.role != UserRole.admin or user.admin_role != "super":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed")
    return user


require_admin = _require_super
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]
