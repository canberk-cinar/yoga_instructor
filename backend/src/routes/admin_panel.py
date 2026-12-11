"""The admin panel (W10): overview, plan features, members and trainers, roles and admins.
Each endpoint checks one permission (`require_perm`); every write is audited."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response

from src.database.db_services import admin as admin_db
from src.database.db_services import billing as billing_db
from src.database.db_services import notifications as notification_db
from src.database.db_services import user as user_db
from src.database.models import TrainerProfile, User, UserRole
from src.routes.deps import DbDep, member_entitlements, require_perm
from src.schemas.admin_panel import (
    AdminRoleIn,
    AdminRowOut,
    AdminStatusOut,
    AuditOut,
    FeaturesIn,
    InviteIn,
    OverrideIn,
    OverviewOut,
    PlanIn,
    RolePermsIn,
    SuspendIn,
    UserDetailOut,
    UserRowOut,
)
from src.shared import admin as admin_catalog
from src.shared.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError
from src.shared.plans import FEATURES, PLANS

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

Admin = Annotated[User, require_perm("overview")]  # the weakest permission every role has by default


async def admin_status(db, user: User) -> AdminStatusOut | None:
    if user.role != UserRole.admin or user.admin_role is None:
        return None
    return AdminStatusOut(role=user.admin_role, perms=sorted(await admin_db.perms_of(db, user.admin_role)))


def _name(u: User, trainer: TrainerProfile | None = None) -> str:
    return (trainer.display_name if trainer else None) or u.display_name or u.email.split("@")[0]


@router.get("/catalog")
async def catalog(_: Admin, db: DbDep) -> dict:
    """Roles, permission groups, plans and switchable features (with the role grants)."""
    return {
        **admin_catalog.catalog(),
        "grants": await admin_db.role_matrix(db),
        "plans": [{"id": k, "name": v["name"], "audience": v["audience"]} for k, v in PLANS.items()],
        "features": [{"id": k, **v} for k, v in FEATURES.items()],
    }


@router.get("/overview", response_model=OverviewOut)
async def overview(_: Admin, db: DbDep) -> OverviewOut:
    return OverviewOut(**await admin_db.overview(db, datetime.now(UTC)))


@router.get("/audit", response_model=list[AuditOut])
async def audit(_: Annotated[User, require_perm("log_view")], db: DbDep) -> list[AuditOut]:
    return [AuditOut(action=a.action, target=a.target, detail=a.detail, admin=e, created_at=a.created_at)
            for a, e in await admin_db.audit_tail(db, 50)]  # fmt: skip


# --- plan features ----------------------------------------------------------------------------


@router.get("/features")
async def features(_: Admin, db: DbDep) -> dict[str, dict[str, bool]]:
    return await admin_db.feature_matrix(db)


@router.put("/features")
async def set_features(
    admin: Annotated[User, require_perm("features_edit")], db: DbDep, req: FeaturesIn
) -> dict[str, dict[str, bool]]:
    """Takes effect for every user of the plan on their next request."""
    changes = []
    for c in req.changes:
        if (
            c.plan not in PLANS
            or c.feature not in FEATURES
            or FEATURES[c.feature]["audience"] != PLANS[c.plan]["audience"]
        ):
            raise InvalidRequestError(f"Unknown plan/feature pair: {c.plan}/{c.feature}")
        changes.append((c.plan, c.feature, c.enabled))
    await admin_db.set_features(db, changes)
    await admin_db.audit(db, admin.user_id, "features.update", None, {"changes": [c.model_dump() for c in req.changes]})
    return await admin_db.feature_matrix(db)


# --- members & trainers -----------------------------------------------------------------------


async def _plan_of(db, user_id: uuid.UUID, audience: str) -> str:
    sub = await billing_db.current(db, user_id, audience)
    return sub.plan if sub else ("free" if audience == "member" else "standard")


@router.get("/accounts", response_model=list[UserRowOut])
async def users(
    _: Annotated[User, require_perm("users_view")],
    db: DbDep,
    kind: Literal["member", "trainer", "admin"] = "member",
    q: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[UserRowOut]:
    rows, _total = await admin_db.search_users(db, kind=kind, q=q, limit=limit, offset=offset)
    out = []
    for u, t in rows:
        audience = "trainer" if kind == "trainer" else "member"
        out.append(UserRowOut(user_id=u.user_id, email=u.email, name=_name(u, t), kind=kind,
                              plan=await _plan_of(db, u.user_id, audience), is_active=u.is_active, created_at=u.created_at))  # fmt: skip
    return out


async def _detail(db, user_id: uuid.UUID) -> UserDetailOut:
    from src.database.db_services import trainer as trainer_db

    u = await user_db.get_by_id(db, user_id)
    if u is None:
        raise NotFoundError("Unknown user")
    t = await trainer_db.profile(db, user_id)
    kind: Literal["member", "trainer", "admin"] = "admin" if u.role == UserRole.admin else "trainer" if t else "member"
    member_plan = await _plan_of(db, user_id, "member")
    ent = await member_entitlements(db, user_id)
    return UserDetailOut(
        user_id=u.user_id, email=u.email, name=_name(u, t), kind=kind, plan=member_plan, is_active=u.is_active,
        created_at=u.created_at, member_plan=member_plan, trainer_plan=await _plan_of(db, user_id, "trainer") if t else None,
        trainer_published=t.published if t else None, features=sorted(ent.features),
        overrides=await admin_db.overrides(db, user_id), admin_role=u.admin_role,
    )  # fmt: skip


@router.get("/accounts/{user_id}", response_model=UserDetailOut)
async def user_detail(_: Annotated[User, require_perm("users_view")], db: DbDep, user_id: uuid.UUID) -> UserDetailOut:
    return await _detail(db, user_id)


@router.post("/accounts/{user_id}/active", response_model=UserDetailOut)
async def set_active(
    admin: Annotated[User, require_perm("suspend")], db: DbDep, user_id: uuid.UUID, req: SuspendIn
) -> UserDetailOut:
    """Suspension blocks the account at once (access tokens are checked against is_active)."""
    if user_id == admin.user_id:
        raise ConflictError("You cannot suspend yourself")
    await admin_db.set_active(db, user_id, req.active)
    await admin_db.audit(
        db, admin.user_id, "user.activate" if req.active else "user.suspend", str(user_id), {"reason": req.reason}
    )
    return await _detail(db, user_id)


@router.post("/accounts/{user_id}/plan", response_model=UserDetailOut)
async def set_plan(
    admin: Annotated[User, require_perm("plan_change")], db: DbDep, user_id: uuid.UUID, req: PlanIn
) -> UserDetailOut:
    """A paid plan for `days` (no payment), or the free plan (ends the current access now)."""
    if PLANS[req.plan]["audience"] != req.audience:
        raise InvalidRequestError("The plan does not belong to this audience")
    if await user_db.get_by_id(db, user_id) is None:
        raise NotFoundError("Unknown user")
    paid = bool(PLANS[req.plan]["paid"])
    await admin_db.grant_plan(db, user_id, req.plan, req.audience, req.days if paid else 0)
    await admin_db.audit(db, admin.user_id, "user.plan", str(user_id), req.model_dump())
    if paid:
        await notification_db.notify(db, user_id, type="pay", title=f"{PLANS[req.plan]['name']} hesabına tanımlandı",
                                     body=f"{req.days} gün boyunca açık.", link="/premium")  # fmt: skip
    return await _detail(db, user_id)


@router.put("/accounts/{user_id}/overrides", response_model=UserDetailOut)
async def set_override(
    admin: Annotated[User, require_perm("override")], db: DbDep, user_id: uuid.UUID, req: OverrideIn
) -> UserDetailOut:
    if req.feature not in FEATURES:
        raise InvalidRequestError("Unknown feature")
    if await user_db.get_by_id(db, user_id) is None:
        raise NotFoundError("Unknown user")
    await admin_db.set_override(db, user_id, req.feature, req.enabled, admin.user_id)
    await admin_db.audit(db, admin.user_id, "user.override", str(user_id), req.model_dump())
    return await _detail(db, user_id)


@router.get("/accounts.csv", response_class=Response)
async def export_users(admin: Annotated[User, require_perm("export")], db: DbDep) -> Response:
    """Account list without health data (e-mail, kind, plan, status, sign-up date)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["email", "kind", "plan", "active", "created_at"])
    for kind in ("member", "trainer"):
        rows, _ = await admin_db.search_users(db, kind=kind, q=None, limit=10_000, offset=0)
        for u, _t in rows:
            w.writerow([u.email, kind, await _plan_of(db, u.user_id, "trainer" if kind == "trainer" else "member"),
                        u.is_active, u.created_at.date().isoformat()])  # fmt: skip
    await admin_db.audit(db, admin.user_id, "users.export", None, {})
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="forma-users.csv"', "Cache-Control": "no-store"})  # fmt: skip


# --- roles & admins ---------------------------------------------------------------------------


@router.get("/admins", response_model=list[AdminRowOut])
async def list_admins(_: Admin, db: DbDep) -> list[AdminRowOut]:
    return [AdminRowOut(user_id=u.user_id, email=u.email, name=_name(u), role=u.admin_role or "super", is_active=u.is_active,
                        last_login_at=u.last_login_at) for u in await admin_db.admins(db)]  # fmt: skip


@router.put("/roles/{role}/perms")
async def set_role_perms(
    admin: Annotated[User, require_perm("admin_manage")], db: DbDep, role: str, req: RolePermsIn
) -> dict:
    if role == admin_catalog.SUPER:
        raise ForbiddenError("The super admin role is locked")
    if role not in admin_catalog.ROLES:
        raise NotFoundError("Unknown role")
    unknown = set(req.perms) - admin_catalog.PERMS
    if unknown:
        raise InvalidRequestError(f"Unknown permissions: {', '.join(sorted(unknown))}")
    await admin_db.set_role_perms(db, role, set(req.perms))
    await admin_db.audit(db, admin.user_id, "role.perms", role, {"perms": sorted(req.perms)})
    return await admin_db.role_matrix(db)


@router.post("/admins", response_model=AdminRowOut)
async def invite(admin: Annotated[User, require_perm("admin_manage")], db: DbDep, req: InviteIn) -> AdminRowOut:
    """Gives an existing account an admin role (admins sign in with their own account)."""
    u = await user_db.get_by_email(db, req.email)
    if u is None:
        raise NotFoundError("No account with this e-mail; the person signs up first")
    if req.role == admin_catalog.SUPER and admin.admin_role != admin_catalog.SUPER:
        raise ForbiddenError("Only a super admin can grant the super admin role")
    u = await admin_db.set_admin(db, u.user_id, req.role)
    await admin_db.audit(db, admin.user_id, "admin.grant", str(u.user_id), {"role": req.role})
    await notification_db.notify(db, u.user_id, type="system", title="Yönetici paneline eklendin",
                                 body=f"Rolün: {admin_catalog.ROLES[req.role]['name']}.", link="/admin")  # fmt: skip
    return AdminRowOut(user_id=u.user_id, email=u.email, name=_name(u), role=req.role, is_active=u.is_active,
                       last_login_at=u.last_login_at)  # fmt: skip


@router.patch("/admins/{user_id}", response_model=list[AdminRowOut])
async def change_admin(
    admin: Annotated[User, require_perm("admin_manage")], db: DbDep, user_id: uuid.UUID, req: AdminRoleIn
) -> list[AdminRowOut]:
    target = await user_db.get_by_id(db, user_id)
    if target is None or target.role != UserRole.admin:
        raise NotFoundError("Unknown admin")
    if admin_catalog.SUPER in (req.role, target.admin_role) and admin.admin_role != admin_catalog.SUPER:
        raise ForbiddenError("Only a super admin can change super admins")
    await admin_db.set_admin(db, user_id, req.role)
    await admin_db.audit(
        db, admin.user_id, "admin.role" if req.role else "admin.remove", str(user_id), {"role": req.role}
    )
    return await list_admins(admin, db)
