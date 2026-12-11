"""Group classes and their enrollments (capacity, waitlist, minimum to run)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Enrollment, GroupClass, User
from src.shared.errors import ConflictError, NotFoundError

MIN_CHECK_BEFORE = timedelta(hours=2)  # classes below their minimum are canceled this long before the start


async def create(db: AsyncSession, trainer_id: uuid.UUID, **fields) -> GroupClass:
    row = GroupClass(trainer_id=trainer_id, **fields)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def get(db: AsyncSession, class_id: uuid.UUID) -> GroupClass:
    row = await db.get(GroupClass, class_id, populate_existing=True)  # fresh after a rollback
    if row is None:
        raise NotFoundError("Unknown class")
    return row


async def counts(db: AsyncSession, class_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
    """class → (enrolled, waitlisted)."""
    if not class_ids:
        return {}
    rows = await db.execute(
        select(Enrollment.class_id, Enrollment.status, func.count())
        .where(Enrollment.class_id.in_(class_ids), Enrollment.status.in_(("enrolled", "waitlisted")))
        .group_by(Enrollment.class_id, Enrollment.status)
    )
    out: dict[uuid.UUID, list[int]] = {}
    for cid, status, n in rows.all():
        out.setdefault(cid, [0, 0])[0 if status == "enrolled" else 1] = int(n)
    return {k: (v[0], v[1]) for k, v in out.items()}


async def catalog(
    db: AsyncSession, *, branch: str | None, mode: str | None, now: datetime, limit: int
) -> list[GroupClass]:
    stmt = select(GroupClass).where(GroupClass.status == "scheduled", GroupClass.starts_at > now)
    if branch:
        stmt = stmt.where((GroupClass.branch == branch) | GroupClass.branch.startswith(f"{branch}:"))
    if mode:
        stmt = stmt.where(GroupClass.mode == mode)
    return list((await db.scalars(stmt.order_by(GroupClass.starts_at).limit(limit))).all())


async def of_trainer(db: AsyncSession, trainer_id: uuid.UUID, limit: int = 100) -> list[GroupClass]:
    rows = await db.scalars(
        select(GroupClass).where(GroupClass.trainer_id == trainer_id).order_by(GroupClass.starts_at.desc()).limit(limit)
    )
    return list(rows.all())


async def enrollment(db: AsyncSession, class_id: uuid.UUID, member_id: uuid.UUID) -> Enrollment | None:
    return await db.scalar(select(Enrollment).where(Enrollment.class_id == class_id, Enrollment.member_id == member_id))


async def _locked(db: AsyncSession, class_id: uuid.UUID) -> GroupClass:
    """The class row locked for this transaction: enrollments for one class are serialised."""
    row = await db.scalar(select(GroupClass).where(GroupClass.class_id == class_id).with_for_update())
    if row is None:
        raise NotFoundError("Unknown class")
    return row


async def enroll(db: AsyncSession, class_id: uuid.UUID, member_id: uuid.UUID, now: datetime) -> str:
    """Joins the class, or its waitlist when full. Returns the new status. Commits."""
    cls = await _locked(db, class_id)
    if cls.status != "scheduled" or cls.starts_at <= now:
        await db.commit()  # nothing changed: end the transaction (frees the lock) without expiring objects
        raise ConflictError("This class is not open for enrollment")
    existing = await enrollment(db, class_id, member_id)
    if existing is not None and existing.status in ("enrolled", "waitlisted"):
        current = existing.status
        await db.commit()  # nothing changed: end the transaction (frees the lock) without expiring objects
        return current
    taken = await db.scalar(
        select(func.count())
        .select_from(Enrollment)
        .where(Enrollment.class_id == class_id, Enrollment.status == "enrolled")
    )
    status = "enrolled" if (taken or 0) < cls.capacity else "waitlisted"
    free = cls.price == 0  # nothing to pay: the seat counts as paid
    if existing is None:
        db.add(Enrollment(class_id=class_id, member_id=member_id, status=status, joined_at=now, paid=free))
    else:
        existing.status, existing.joined_at, existing.paid = status, now, free
    await db.commit()
    return status


async def leave(db: AsyncSession, class_id: uuid.UUID, member_id: uuid.UUID) -> uuid.UUID | None:
    """Leaves the class or the waitlist; a freed seat goes to the first on the waitlist, whose id is
    returned (to notify them). Commits."""
    await _locked(db, class_id)
    row = await enrollment(db, class_id, member_id)
    if row is None or row.status == "left":
        await db.commit()  # nothing changed: end the transaction (frees the lock) without expiring objects
        raise NotFoundError("You are not in this class")
    was_enrolled = row.status == "enrolled"
    row.status = "left"
    promoted: uuid.UUID | None = None
    if was_enrolled:
        nxt = await db.scalar(
            select(Enrollment)
            .where(Enrollment.class_id == class_id, Enrollment.status == "waitlisted")
            .order_by(Enrollment.joined_at)
            .limit(1)
        )
        if nxt is not None:
            nxt.status = "enrolled"
            promoted = nxt.member_id
    await db.commit()
    return promoted


async def participants(db: AsyncSession, class_id: uuid.UUID) -> list[tuple[Enrollment, str | None]]:
    rows = await db.execute(
        select(Enrollment, User.display_name)
        .join(User, User.user_id == Enrollment.member_id)
        .where(Enrollment.class_id == class_id, Enrollment.status.in_(("enrolled", "waitlisted")))
        .order_by(Enrollment.status, Enrollment.joined_at)
    )
    return [(e, n) for e, n in rows.all()]


async def member_ids(db: AsyncSession, class_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await db.scalars(
        select(Enrollment.member_id).where(
            Enrollment.class_id == class_id, Enrollment.status.in_(("enrolled", "waitlisted"))
        )
    )
    return list(rows.all())


async def cancel(db: AsyncSession, cls: GroupClass, reason: str) -> list[uuid.UUID]:
    """Cancels the class; returns everyone who was in it (to notify). Commits."""
    if cls.status != "scheduled":
        raise ConflictError("This class is not scheduled")
    ids = await member_ids(db, cls.class_id)
    cls.status, cls.cancel_reason = "canceled", reason[:200]
    await db.commit()
    return ids


async def mark_attended(db: AsyncSession, class_id: uuid.UUID, present: set[uuid.UUID]) -> None:
    rows = (
        await db.scalars(select(Enrollment).where(Enrollment.class_id == class_id, Enrollment.status == "enrolled"))
    ).all()
    for e in rows:
        e.attended = e.member_id in present
    await db.commit()


async def mine(db: AsyncSession, member_id: uuid.UUID) -> list[tuple[GroupClass, Enrollment]]:
    rows = await db.execute(
        select(GroupClass, Enrollment)
        .join(Enrollment, Enrollment.class_id == GroupClass.class_id)
        .where(Enrollment.member_id == member_id, Enrollment.status.in_(("enrolled", "waitlisted")))
        .order_by(GroupClass.starts_at.desc())
        .limit(100)
    )
    return [(c, e) for c, e in rows.all()]


async def cancel_under_minimum(db: AsyncSession, now: datetime) -> list[tuple[GroupClass, list[uuid.UUID]]]:
    """Lifecycle job (every few minutes): scheduled classes starting within two hours that have not
    reached their minimum are canceled. Returns (class, members) to notify and refund. Commits."""
    due = (
        await db.scalars(
            select(GroupClass).where(
                GroupClass.status == "scheduled",
                GroupClass.starts_at > now,
                GroupClass.starts_at <= now + MIN_CHECK_BEFORE,
            )
        )
    ).all()
    out = []
    c = await counts(db, [x.class_id for x in due])
    for cls in due:
        if c.get(cls.class_id, (0, 0))[0] < cls.min_participants:
            ids = await member_ids(db, cls.class_id)
            cls.status, cls.cancel_reason = "canceled", "minimum"
            out.append((cls, ids))
    await db.commit()
    return out


async def finish_past(db: AsyncSession, now: datetime) -> int:
    result = await db.execute(
        update(GroupClass)
        .where(
            GroupClass.status == "scheduled",
            GroupClass.starts_at + func.make_interval(0, 0, 0, 0, 0, GroupClass.minutes) <= now,
        )
        .values(status="done")
    )
    await db.commit()
    return getattr(result, "rowcount", 0) or 0


async def mark_paid(db: AsyncSession, class_id: uuid.UUID, member_id: uuid.UUID) -> bool:
    """Marks a seat paid if the member still holds it. Commits."""
    done = await db.execute(
        update(Enrollment)
        .where(Enrollment.class_id == class_id, Enrollment.member_id == member_id, Enrollment.status == "enrolled")
        .values(paid=True)
        .returning(Enrollment.enrollment_id)
    )
    ok = done.scalar_one_or_none() is not None
    await db.commit()
    return ok


async def was_paid(db: AsyncSession, class_id: uuid.UUID, member_id: uuid.UUID) -> bool:
    e = await enrollment(db, class_id, member_id)
    return bool(e and e.paid)


async def paid_members(db: AsyncSession, class_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await db.scalars(
        select(Enrollment.member_id).where(Enrollment.class_id == class_id, Enrollment.paid.is_(True),
                                           Enrollment.status == "enrolled")
    )  # fmt: skip
    return list(rows.all())


async def release_unpaid(db: AsyncSession, deadline: datetime, now: datetime) -> list[tuple[GroupClass, uuid.UUID]]:
    """Seats not paid by the deadline (two hours before the start) are released. Commits."""
    rows = await db.execute(
        select(GroupClass, Enrollment)
        .join(Enrollment, Enrollment.class_id == GroupClass.class_id)
        .where(GroupClass.status == "scheduled", GroupClass.starts_at <= deadline, GroupClass.starts_at > now,
               Enrollment.status == "enrolled", Enrollment.paid.is_(False))
    )  # fmt: skip
    out = []
    for cls, e in rows.all():
        e.status = "left"
        out.append((cls, e.member_id))
    await db.commit()
    return out
