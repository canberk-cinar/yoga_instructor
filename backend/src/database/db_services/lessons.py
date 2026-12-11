"""Lesson plans: the ready-made library (synced from the generator) and trainers' own lessons;
saved stick-figure animations."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import GroupClass, LessonPlan, SavedAnimation
from src.services.training.lesson_library import LessonDraft
from src.shared.errors import ConflictError, NotFoundError

MAX_OWN = 200


async def sync_library(db: AsyncSession, drafts: tuple[LessonDraft, ...]) -> int:
    """Upserts the generated library by key. Content follows the generator; a lesson's review status
    (approved) is kept. Commits."""
    for i in range(0, len(drafts), 100):
        rows = [{"library_key": d.key, "status": "draft", "branch": d.branch, "variant": d.variant, "level": d.level,
                 "minutes": d.minutes, "place": d.place, "title": d.title, "blurb": d.blurb, "blocks": d.blocks,
                 "notice": d.notice} for d in drafts[i : i + 100]]  # fmt: skip
        stmt = insert(LessonPlan).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[LessonPlan.library_key],
            set_={
                c: stmt.excluded[c]
                for c in ("branch", "variant", "level", "minutes", "place", "title", "blurb", "blocks", "notice")
            },
        )
        await db.execute(stmt)
    await db.commit()
    return len(drafts)


async def browse(
    db: AsyncSession,
    *,
    branch: str | None,
    level: str | None,
    max_minutes: int | None,
    q: str | None,
    limit: int,
    offset: int,
) -> tuple[list[LessonPlan], int]:
    stmt = select(LessonPlan).where(LessonPlan.owner_id.is_(None))
    if branch:
        stmt = stmt.where(LessonPlan.branch == branch)
    if level:
        stmt = stmt.where(LessonPlan.level == level)
    if max_minutes:
        stmt = stmt.where(LessonPlan.minutes <= max_minutes)
    if q:
        stmt = stmt.where(LessonPlan.title.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await db.scalars(
        stmt.order_by(LessonPlan.branch, LessonPlan.variant, LessonPlan.minutes).limit(limit).offset(offset)
    )
    return list(rows.all()), total


async def branch_counts(db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(
        select(LessonPlan.branch, func.count()).where(LessonPlan.owner_id.is_(None)).group_by(LessonPlan.branch)
    )
    return {b: int(n) for b, n in rows.all()}


async def get_visible(db: AsyncSession, user_id: uuid.UUID, lesson_id: uuid.UUID) -> LessonPlan:
    """A library lesson, or one of the user's own."""
    row = await db.get(LessonPlan, lesson_id)
    if row is None or (row.owner_id is not None and row.owner_id != user_id):
        raise NotFoundError("Unknown lesson")
    return row


async def own(db: AsyncSession, owner_id: uuid.UUID, lesson_id: uuid.UUID) -> LessonPlan:
    row = await db.get(LessonPlan, lesson_id)
    if row is None or row.owner_id != owner_id:
        raise NotFoundError("Unknown lesson")
    return row


async def mine(db: AsyncSession, owner_id: uuid.UUID) -> list[LessonPlan]:
    rows = await db.scalars(
        select(LessonPlan).where(LessonPlan.owner_id == owner_id).order_by(LessonPlan.updated_at.desc())
    )
    return list(rows.all())


async def create_own(db: AsyncSession, owner_id: uuid.UUID, fields: dict[str, Any]) -> LessonPlan:
    n = await db.scalar(select(func.count()).select_from(LessonPlan).where(LessonPlan.owner_id == owner_id)) or 0
    if n >= MAX_OWN:
        raise ConflictError("Lesson limit reached; delete an old lesson first")
    row = LessonPlan(owner_id=owner_id, status="private", **fields)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def update_own(
    db: AsyncSession, owner_id: uuid.UUID, lesson_id: uuid.UUID, changes: dict[str, Any]
) -> LessonPlan:
    row = await own(db, owner_id, lesson_id)
    for k, v in changes.items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return row


async def delete_own(db: AsyncSession, owner_id: uuid.UUID, lesson_id: uuid.UUID) -> None:
    await own(db, owner_id, lesson_id)
    await db.execute(delete(LessonPlan).where(LessonPlan.lesson_id == lesson_id))
    await db.commit()


async def set_review(db: AsyncSession, lesson_id: uuid.UUID, approved: bool, by: uuid.UUID) -> LessonPlan:
    row = await db.get(LessonPlan, lesson_id)
    if row is None or row.owner_id is not None:
        raise NotFoundError("Unknown library lesson")
    row.status, row.reviewed_by = ("approved" if approved else "draft"), by
    await db.commit()
    await db.refresh(row)
    return row


async def taught(db: AsyncSession, trainer_id: uuid.UUID) -> list[LessonPlan]:
    """Lessons the trainer owns or attached to their classes (the assistant's material)."""
    own_rows = await mine(db, trainer_id)
    via_classes = await db.scalars(
        select(LessonPlan)
        .join(GroupClass, GroupClass.lesson_id == LessonPlan.lesson_id)
        .where(GroupClass.trainer_id == trainer_id)
    )
    seen = {r.lesson_id for r in own_rows}
    return own_rows + [r for r in via_classes.all() if r.lesson_id not in seen]


# --- animations -------------------------------------------------------------------------------


async def animations(db: AsyncSession, trainer_id: uuid.UUID) -> list[SavedAnimation]:
    rows = await db.scalars(select(SavedAnimation).where(SavedAnimation.trainer_id == trainer_id)
                            .order_by(SavedAnimation.created_at.desc()).limit(100))  # fmt: skip
    return list(rows.all())


async def save_animation(db: AsyncSession, trainer_id: uuid.UUID, fields: dict[str, Any]) -> SavedAnimation:
    row = SavedAnimation(trainer_id=trainer_id, **fields)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def delete_animation(db: AsyncSession, trainer_id: uuid.UUID, animation_id: uuid.UUID) -> None:
    row = await db.get(SavedAnimation, animation_id)
    if row is None or row.trainer_id != trainer_id:
        raise NotFoundError("Unknown animation")
    await db.delete(row)
    await db.commit()
