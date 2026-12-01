"""Admin: list accounts and grant / take back the reviewer role (with an expertise).

Admin accounts themselves are created by seed_admin.py only and cannot be changed here."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.auth.dependencies import require_admin
from src.database.db_services import user as user_db
from src.database.models import Expertise, UserRole
from src.routes.deps import DbDep
from src.schemas.common import Page
from src.schemas.review import AdminUserOut, UserAccessIn

router = APIRouter(prefix="/api/v1/admin/users", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("", response_model=Page[AdminUserOut])
async def list_users(
    db: DbDep,
    role: UserRole | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[AdminUserOut]:
    rows, total = await user_db.list_users(db, role=role, offset=offset, limit=limit)
    return Page(items=[AdminUserOut.model_validate(u) for u in rows], total=total, limit=limit, offset=offset)


@router.patch("/{user_id}", response_model=AdminUserOut)
async def update_access(db: DbDep, user_id: uuid.UUID, req: UserAccessIn) -> AdminUserOut:
    """Role and expertise take effect on the user's next request (the role is read per request);
    is_active=false blocks access tokens and refresh at once."""
    user = await user_db.update_access(
        db,
        user_id,
        role=UserRole(req.role),
        expertise=Expertise(req.expertise) if req.expertise else None,
        is_active=req.is_active,
    )
    return AdminUserOut.model_validate(user)
