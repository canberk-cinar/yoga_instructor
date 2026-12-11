"""Trainer lesson tools (W9a): the ready-made library, own lessons, the lesson assistant, animations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import admin as admin_db
from src.database.db_services import lessons as lessons_db
from src.database.db_services import trainer as trainer_db
from src.database.models import LessonPlan, User, UserRole
from src.routes.deps import DbDep, rate_limit, require_perm
from src.schemas.lesson import (
    AnimationIn,
    AnimationOut,
    AssistantIn,
    AssistantOut,
    LessonIn,
    LessonOut,
    LessonPatch,
    LibraryOut,
    ReviewIn,
)
from src.services.trainers import unknown_branches
from src.services.training.assistant import AREAS, respond
from src.services.training.lesson_library import build_lesson, library, moves_of, seed_data
from src.shared.errors import ForbiddenError, InvalidRequestError

router = APIRouter(prefix="/api/v1", tags=["lessons"])


async def _trainer_or_moderator(db, user: User) -> None:
    """The library is for approved trainers (and content admins)."""
    if await trainer_db.profile(db, user.user_id) is not None:
        return
    if user.role == UserRole.admin and "library_manage" in await admin_db.perms_of(db, user.admin_role):
        return
    raise ForbiddenError("trainer_only")


def out(row: LessonPlan, viewer: uuid.UUID | None = None) -> LessonOut:
    o = LessonOut.model_validate(row)
    o.library, o.owned = row.owner_id is None, row.owner_id is not None and row.owner_id == viewer
    return o


@router.get("/lessons/library", response_model=LibraryOut)
async def browse(
    user: CurrentUser,
    db: DbDep,
    branch: str | None = Query(default=None, max_length=30),
    level: str | None = Query(default=None, max_length=14),
    max_minutes: int | None = Query(default=None, ge=10, le=180),
    q: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> LibraryOut:
    await _trainer_or_moderator(db, user)
    rows, total = await lessons_db.browse(
        db, branch=branch, level=level, max_minutes=max_minutes, q=q, limit=limit, offset=offset
    )
    return LibraryOut(total=total, counts=await lessons_db.branch_counts(db), items=[out(r) for r in rows])


@router.get("/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson(user: CurrentUser, db: DbDep, lesson_id: uuid.UUID) -> LessonOut:
    await _trainer_or_moderator(db, user)
    return out(await lessons_db.get_visible(db, user.user_id, lesson_id), user.user_id)


@router.post("/lessons/{lesson_id}/copy", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def copy(user: CurrentUser, db: DbDep, lesson_id: uuid.UUID) -> LessonOut:
    """ "Derse dönüştür": the trainer's own editable copy."""
    if await trainer_db.profile(db, user.user_id) is None:
        raise ForbiddenError("trainer_only")
    src = await lessons_db.get_visible(db, user.user_id, lesson_id)
    row = await lessons_db.create_own(db, user.user_id, {
        "based_on": src.lesson_id, "branch": src.branch, "variant": src.variant, "level": src.level, "minutes": src.minutes,
        "place": src.place, "title": src.title, "blurb": src.blurb, "blocks": src.blocks, "notice": src.notice,
    })  # fmt: skip
    return out(row, user.user_id)


@router.get("/trainer/lessons", response_model=list[LessonOut])
async def my_lessons(user: CurrentUser, db: DbDep) -> list[LessonOut]:
    return [out(r, user.user_id) for r in await lessons_db.mine(db, user.user_id)]


@router.post("/trainer/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(user: CurrentUser, db: DbDep, req: LessonIn) -> LessonOut:
    if await trainer_db.profile(db, user.user_id) is None:
        raise ForbiddenError("trainer_only")
    if unknown_branches([req.branch]):
        raise InvalidRequestError("Unknown branch")
    fields = req.model_dump()
    fields["blocks"] = [b.model_dump() for b in req.blocks]
    return out(await lessons_db.create_own(db, user.user_id, fields), user.user_id)


@router.patch("/trainer/lessons/{lesson_id}", response_model=LessonOut)
async def edit_lesson(user: CurrentUser, db: DbDep, lesson_id: uuid.UUID, req: LessonPatch) -> LessonOut:
    changes = req.model_dump(exclude_unset=True)
    if req.blocks is not None:
        changes["blocks"] = [b.model_dump() for b in req.blocks]
    return out(await lessons_db.update_own(db, user.user_id, lesson_id, changes), user.user_id)


@router.delete("/trainer/lessons/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(user: CurrentUser, db: DbDep, lesson_id: uuid.UUID) -> None:
    await lessons_db.delete_own(db, user.user_id, lesson_id)


@router.post("/admin/lessons/{lesson_id}/review", response_model=LessonOut)
async def review(
    admin: Annotated[User, require_perm("library_manage")], db: DbDep, lesson_id: uuid.UUID, req: ReviewIn
) -> LessonOut:
    """Content review: an approved library lesson loses the draft badge."""
    row = await lessons_db.set_review(db, lesson_id, req.approved, admin.user_id)
    await admin_db.audit(
        db, admin.user_id, "lesson.approve" if req.approved else "lesson.unapprove", str(lesson_id), {}
    )
    return out(row)


@router.post("/trainer/assistant", response_model=AssistantOut, dependencies=[rate_limit("assistant", "60/hour")])
async def assistant(user: CurrentUser, db: DbDep, req: AssistantIn) -> AssistantOut:
    """Rule-based for now (no LLM): analyses the trainer's lessons, suggests moves for weak areas,
    drafts a plan from the library generator for the trainer's first branch."""
    prof = await trainer_db.profile(db, user.user_id)
    if prof is None:
        raise ForbiddenError("trainer_only")
    lessons = await lessons_db.taught(db, user.user_id)
    reply = respond(req.message, [moves_of(r.blocks) for r in lessons], prof.display_name.split()[0])
    plan = None
    if reply.intent == "plan":
        branch = (prof.branches[0] if prof.branches else "yoga").split(":")
        pool = [d for d in library() if d.branch == branch[0] and (len(branch) == 1 or d.variant == branch[1])]
        if pool:
            pick = pool[len(lessons) % len(pool)]
            d = build_lesson(pick.branch, pick.variant, pick.level, pick.minutes, len(lessons) + 1, seed_data())
            plan = LessonOut(lesson_id=uuid.uuid4(), status="private", owned=False, library=False, branch=d.branch,
                             variant=d.variant, level=d.level, minutes=d.minutes, place=d.place, title=d.title, blurb=d.blurb,
                             blocks=d.blocks, notice=d.notice, based_on=None, updated_at=datetime.now(UTC))  # fmt: skip
    return AssistantOut(text=reply.text, intent=reply.intent, coverage={AREAS[k][0]: v for k, v in reply.coverage.items()},
                        suggestions=reply.suggestions, chips=reply.chips, plan=plan, lessons_seen=len(lessons))  # fmt: skip


@router.get("/trainer/animations", response_model=list[AnimationOut])
async def my_animations(user: CurrentUser, db: DbDep) -> list[AnimationOut]:
    return [AnimationOut.model_validate(a) for a in await lessons_db.animations(db, user.user_id)]


@router.post("/trainer/animations", response_model=AnimationOut, status_code=status.HTTP_201_CREATED)
async def save_animation(user: CurrentUser, db: DbDep, req: AnimationIn) -> AnimationOut:
    if await trainer_db.profile(db, user.user_id) is None:
        raise ForbiddenError("trainer_only")
    if req.lesson_id is not None:
        await lessons_db.own(db, user.user_id, req.lesson_id)
    return AnimationOut.model_validate(await lessons_db.save_animation(db, user.user_id, req.model_dump()))


@router.delete("/trainer/animations/{animation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_animation(user: CurrentUser, db: DbDep, animation_id: uuid.UUID) -> None:
    await lessons_db.delete_animation(db, user.user_id, animation_id)
