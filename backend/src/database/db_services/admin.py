"""Admin panel data: role permissions, plan features, per-user overrides, audit log, overview numbers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, distinct, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    AdminAudit,
    AdminRolePerm,
    Booking,
    Enrollment,
    FeatureOverride,
    GroupClass,
    LLMRequestLog,
    PlanFeature,
    Program,
    Subscription,
    TrainerApplication,
    TrainerProfile,
    User,
    UserRole,
    WorkoutLog,
)
from src.shared.admin import PERMS, SUPER
from src.shared.errors import ConflictError, NotFoundError

# --- roles & permissions ----------------------------------------------------------------------


async def perms_of(db: AsyncSession, role: str | None) -> frozenset[str]:
    if role is None:
        return frozenset()
    if role == SUPER:
        return PERMS
    rows = await db.scalars(select(AdminRolePerm.perm).where(AdminRolePerm.role == role))
    return frozenset(rows.all()) & PERMS


async def role_matrix(db: AsyncSession) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for role, perm in (await db.execute(select(AdminRolePerm.role, AdminRolePerm.perm))).all():
        out.setdefault(role, []).append(perm)
    return out


async def set_role_perms(db: AsyncSession, role: str, perms: set[str]) -> None:
    """Replaces a (non-super) role's grants. Commits."""
    await db.execute(delete(AdminRolePerm).where(AdminRolePerm.role == role))
    if perms:
        await db.execute(insert(AdminRolePerm).values([{"role": role, "perm": p} for p in sorted(perms)]))
    await db.commit()


async def admins(db: AsyncSession) -> list[User]:
    rows = await db.scalars(select(User).where(User.role == UserRole.admin).order_by(User.created_at))
    return list(rows.all())


async def set_admin(db: AsyncSession, user_id: uuid.UUID, role: str | None) -> User:
    """Makes a user an admin with `role`, or (None) back into a member. The last super admin stays. Commits."""
    user = await db.scalar(select(User).where(User.user_id == user_id).with_for_update())
    if user is None:
        raise NotFoundError("Unknown user")
    if user.admin_role == SUPER and role != SUPER:
        supers = await db.scalar(
            select(func.count()).select_from(User).where(User.admin_role == SUPER, User.is_active.is_(True))
        )
        if (supers or 0) <= 1:
            await db.commit()
            raise ConflictError("The last super admin cannot be removed")
    user.role = UserRole.admin if role else UserRole.member
    user.admin_role = role
    await db.commit()
    await db.refresh(user)
    return user


# --- plan features & overrides ----------------------------------------------------------------


async def plan_features(db: AsyncSession, plan: str) -> frozenset[str] | None:
    """The plan's enabled features; None when the plan has no rows (use the code defaults)."""
    rows = (await db.execute(select(PlanFeature.feature, PlanFeature.enabled).where(PlanFeature.plan == plan))).all()
    if not rows:
        return None
    return frozenset(f for f, on in rows if on)


async def feature_matrix(db: AsyncSession) -> dict[str, dict[str, bool]]:
    out: dict[str, dict[str, bool]] = {}
    for plan, feature, on in (
        await db.execute(select(PlanFeature.plan, PlanFeature.feature, PlanFeature.enabled))
    ).all():
        out.setdefault(plan, {})[feature] = on
    return out


async def set_features(db: AsyncSession, changes: list[tuple[str, str, bool]]) -> None:
    """Upserts (plan, feature, enabled) rows. Commits."""
    for plan, feature, on in changes:
        stmt = insert(PlanFeature).values(plan=plan, feature=feature, enabled=on)
        await db.execute(stmt.on_conflict_do_update(index_elements=[PlanFeature.plan, PlanFeature.feature],
                                                    set_={"enabled": on}))  # fmt: skip
    await db.commit()


async def overrides(db: AsyncSession, user_id: uuid.UUID) -> dict[str, bool]:
    rows = await db.execute(
        select(FeatureOverride.feature, FeatureOverride.enabled).where(FeatureOverride.user_id == user_id)
    )
    return {str(f): bool(on) for f, on in rows.all()}


async def set_override(db: AsyncSession, user_id: uuid.UUID, feature: str, enabled: bool | None, by: uuid.UUID) -> None:
    """True / False = grant / revoke; None = back to the plan. Commits."""
    if enabled is None:
        await db.execute(
            delete(FeatureOverride).where(FeatureOverride.user_id == user_id, FeatureOverride.feature == feature)
        )
    else:
        stmt = insert(FeatureOverride).values(user_id=user_id, feature=feature, enabled=enabled, set_by=by)
        await db.execute(stmt.on_conflict_do_update(index_elements=[FeatureOverride.user_id, FeatureOverride.feature],
                                                    set_={"enabled": enabled, "set_by": by, "created_at": func.now()}))  # fmt: skip
    await db.commit()


# --- members & trainers -----------------------------------------------------------------------


async def search_users(
    db: AsyncSession, *, kind: str, q: str | None, limit: int, offset: int
) -> tuple[list[tuple[User, TrainerProfile | None]], int]:
    """kind member | trainer (approved trainers) | admin."""
    stmt = select(User, TrainerProfile).outerjoin(TrainerProfile, TrainerProfile.user_id == User.user_id)
    if kind == "trainer":
        stmt = stmt.where(TrainerProfile.user_id.is_not(None))
    elif kind == "admin":
        stmt = stmt.where(User.role == UserRole.admin)
    else:
        stmt = stmt.where(TrainerProfile.user_id.is_(None), User.role != UserRole.admin)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(
            or_(User.email.ilike(like), User.display_name.ilike(like), TrainerProfile.display_name.ilike(like))
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (await db.execute(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset))).all()
    return [(u, t) for u, t in rows], total


async def set_active(db: AsyncSession, user_id: uuid.UUID, active: bool) -> User:
    """Suspends or reactivates an account (tokens stop working at once: they check is_active). Commits."""
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("Unknown user")
    if not active and user.role == UserRole.admin:
        await db.commit()
        raise ConflictError("Remove the admin role before suspending")
    user.is_active = active
    await db.commit()
    await db.refresh(user)
    return user


async def grant_plan(db: AsyncSession, user_id: uuid.UUID, plan: str, audience: str, days: int) -> None:
    """Admin plan change: a paid plan for `days`, or (free plan) end the current access now. Commits."""
    now = datetime.now(UTC)
    await db.execute(
        update(Subscription)
        .where(Subscription.user_id == user_id, Subscription.audience == audience, Subscription.access_until > now)
        .values(access_until=now, status="canceled", canceled_at=now)
    )
    if days > 0:
        db.add(Subscription(user_id=user_id, audience=audience, plan=plan, period="month", status="active",
                            access_until=now + timedelta(days=days), provider="admin"))  # fmt: skip
    await db.commit()


# --- audit ------------------------------------------------------------------------------------


async def audit(db: AsyncSession, admin_id: uuid.UUID, action: str, target: str | None, detail: dict[str, Any]) -> None:
    db.add(AdminAudit(admin_id=admin_id, action=action, target=target, detail=detail))
    await db.commit()


async def audit_tail(db: AsyncSession, limit: int = 30) -> list[tuple[AdminAudit, str | None]]:
    rows = await db.execute(
        select(AdminAudit, User.email).outerjoin(User, User.user_id == AdminAudit.admin_id)
        .order_by(AdminAudit.created_at.desc()).limit(limit)
    )  # fmt: skip
    return [(a, e) for a, e in rows.all()]


# --- overview ---------------------------------------------------------------------------------


async def overview(db: AsyncSession, now: datetime) -> dict[str, Any]:
    week = now - timedelta(days=7)
    month = now - timedelta(days=30)
    members_q = select(User.user_id).where(User.role != UserRole.admin)
    members = await db.scalar(select(func.count()).select_from(members_q.subquery())) or 0
    new_members = await db.scalar(
        select(func.count()).select_from(User).where(User.role != UserRole.admin, User.created_at >= week)
    ) or 0  # fmt: skip
    trainers = (
        await db.scalar(select(func.count()).select_from(TrainerProfile).where(TrainerProfile.published.is_(True))) or 0
    )
    pending = await db.scalar(
        select(func.count()).select_from(TrainerApplication).where(TrainerApplication.status == "pending")
    ) or 0  # fmt: skip
    lessons = await db.scalar(
        select(func.count()).select_from(Booking).where(Booking.starts_at >= week, Booking.starts_at < now + timedelta(days=7),
                                                        Booking.status.in_(("confirmed", "completed")))
    ) or 0  # fmt: skip
    classes = (await db.execute(
        select(func.count(), func.coalesce(func.sum(GroupClass.capacity), 0)).where(
            GroupClass.starts_at >= week, GroupClass.status.in_(("scheduled", "done")))
    )).one()  # fmt: skip
    seats = await db.scalar(
        select(func.count()).select_from(Enrollment).join(GroupClass, GroupClass.class_id == Enrollment.class_id)
        .where(GroupClass.starts_at >= week, GroupClass.status.in_(("scheduled", "done")), Enrollment.status == "enrolled")
    ) or 0  # fmt: skip
    premium = await db.scalar(
        select(func.count(distinct(Subscription.user_id))).where(
            Subscription.audience == "member", Subscription.plan == "premium", Subscription.access_until > now)
    ) or 0  # fmt: skip
    # Real usage in the last 30 days (distinct users), from data the app already keeps
    ai = (
        await db.scalar(select(func.count(distinct(LLMRequestLog.user_id))).where(LLMRequestLog.created_at >= month))
        or 0
    )
    trained = (
        await db.scalar(select(func.count(distinct(WorkoutLog.user_id))).where(WorkoutLog.finished_at >= month)) or 0
    )
    programs = await db.scalar(select(func.count(distinct(Program.user_id))).where(Program.status == "active")) or 0
    booked = await db.scalar(select(func.count(distinct(Booking.member_id))).where(Booking.created_at >= month)) or 0
    enrolled = (
        await db.scalar(select(func.count(distinct(Enrollment.member_id))).where(Enrollment.joined_at >= month)) or 0
    )
    return {
        "members": members, "new_members": new_members, "trainers": trainers, "pending_applications": pending,
        "lessons_week": lessons + seats, "class_fill_pct": round(100 * seats / classes[1]) if classes[1] else None,
        "premium": premium,
        "usage": {"ai_coach": ai, "workouts": trained, "programs": programs, "bookings": booked, "classes": enrolled},
    }  # fmt: skip
