"""Logging a workout and the after-workout review (difficulty, mood, pain) with the coach's feedback."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import consent as consent_db
from src.database.db_services import profile as profile_db
from src.database.db_services import training as training_db
from src.database.models import WorkoutLog
from src.routes.deps import DbDep
from src.routes.program import program_input
from src.schemas.training import RecordOut, ReviewIn, ReviewOut, SetIn, WorkoutIn, WorkoutOut
from src.services.training.generator import LEVEL_RANK, alternatives, available_equipment
from src.services.training.library import load_library
from src.services.training.progression import estimated_1rm, feedback

router = APIRouter(prefix="/api/v1/workouts", tags=["training"])


async def workout_out(db, log: WorkoutLog) -> WorkoutOut:
    lib = load_library()
    planned = None
    if log.session_id is not None:
        s = await training_db.own_session(db, log.user_id, log.session_id)
        planned = sum(int(i["sets"]) for i in s.items)
    # Personal records: best estimated 1RM per exercise, against every earlier workout.
    best_before: dict[str, float] = {}
    for prev in await training_db.previous_logs(db, log.user_id, before=log.finished_at):
        for x in prev.sets:
            e1 = estimated_1rm(float(x.get("load_kg") or 0), int(x.get("reps") or 0))
            best_before[x["exercise"]] = max(best_before.get(x["exercise"], 0.0), e1)
    records: dict[str, RecordOut] = {}
    for x in log.sets:
        load, reps = float(x.get("load_kg") or 0), int(x.get("reps") or 0)
        e1 = estimated_1rm(load, reps)
        ex = x["exercise"]
        if (
            e1 > 0
            and ex in best_before
            and e1 > best_before[ex]
            and (ex not in records or e1 > estimated_1rm(records[ex].load_kg, records[ex].reps))
        ):
            records[ex] = RecordOut(exercise=ex, name=lib[ex].tr if ex in lib else ex, load_kg=load, reps=reps)
    return WorkoutOut(
        log_id=log.log_id,
        session_id=log.session_id,
        started_at=log.started_at,
        finished_at=log.finished_at,
        duration_min=max(1, round((log.finished_at - log.started_at).total_seconds() / 60)),
        volume_kg=round(sum(float(x.get("load_kg") or 0) * int(x.get("reps") or 0) for x in log.sets), 1),
        sets_done=len(log.sets),
        sets_planned=planned,
        records=list(records.values()),
        sets=[SetIn(**x) for x in log.sets],
        rpe=log.rpe,
        mood=log.mood,
        pain_areas=list(log.pain_areas or []),
    )


@router.post("", response_model=WorkoutOut, status_code=status.HTTP_201_CREATED)
async def log_workout(user: CurrentUser, db: DbDep, req: WorkoutIn) -> WorkoutOut:
    log = await training_db.log_workout(
        db,
        user.user_id,
        session_id=req.session_id,
        started_at=req.started_at,
        finished_at=req.finished_at,
        sets=[s.model_dump(exclude_none=True) for s in req.sets],
    )
    return await workout_out(db, log)


@router.get("/{log_id}", response_model=WorkoutOut)
async def get_workout(user: CurrentUser, db: DbDep, log_id: uuid.UUID) -> WorkoutOut:
    return await workout_out(db, await training_db.own_workout(db, user.user_id, log_id))


@router.post("/{log_id}/review", response_model=ReviewOut)
async def review_workout(user: CurrentUser, db: DbDep, log_id: uuid.UUID, req: ReviewIn) -> ReviewOut:
    """Difficulty (RPE 1-10), mood and pain. Pain areas are health data: without the health_data
    consent they are neither stored nor used (pain_needs_consent=true). With it, they are added to the
    profile and the upcoming sessions drop the exercises that load those areas."""
    consented = await consent_db.has_scope(db, user.user_id, "health_data")
    pain = req.pain_areas if consented else []
    log = await training_db.review_workout(db, user.user_id, log_id, rpe=req.rpe, mood=req.mood, pain_areas=pain)
    if pain:
        profile = await profile_db.get_or_create(db, user.user_id)
        merged = sorted(set(profile.pain_areas or []) | set(pain))
        profile = await profile_db.update(db, user.user_id, {"pain_areas": merged})
        await _restrict_upcoming(db, user.user_id, frozenset(merged), profile)
    fb = feedback(req.rpe, req.mood, pain)
    return ReviewOut(
        workout=await workout_out(db, log),
        feedback=fb.text,
        adjustment=fb.adjustment,
        pain_needs_consent=bool(req.pain_areas) and not consented,
    )


async def _restrict_upcoming(db, user_id: uuid.UUID, pain: frozenset[str], profile) -> None:
    """Swap (or drop) upcoming exercises that load a painful area. Only ever removes load."""
    lib = load_library()
    p = program_input(profile)
    avail, level = available_equipment(p.place, p.equipment), LEVEL_RANK.get(p.level, 1)
    try:
        program = await training_db.active_program(db, user_id)
    except training_db.NoProgram:
        return
    today = datetime.now(UTC).date()
    for s in await training_db.sessions_of(db, program.program_id):
        if s.scheduled_on <= today:
            continue
        for index in range(len(s.items) - 1, -1, -1):
            ex = lib.get(s.items[index]["exercise"])
            if ex is None or not (ex.stress & pain):
                continue
            used = {i["exercise"] for i in s.items}
            options = alternatives(ex.slug, avail, level, pain, exclude=used)
            if options:
                await training_db.replace_item(
                    db, user_id, s.session_id, index, {**s.items[index], "exercise": options[0].slug}
                )
            else:
                await training_db.drop_item(db, user_id, s.session_id, index)
            s = await training_db.own_session(db, user_id, s.session_id)
