"""The user's training program: generate from the profile, read, move a day, swap an exercise."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime

from fastapi import APIRouter, status

from src.auth.dependencies import CurrentUser
from src.database.db_services import notifications as notification_db
from src.database.db_services import profile as profile_db
from src.database.db_services import training as training_db
from src.database.models import ProgramSession, UserProfile
from src.routes.deps import DbDep, member_entitlements
from src.schemas.training import AlternativeOut, ItemOut, MoveIn, ProgramOut, SessionOut, SwapIn
from src.services.training.generator import LEVEL_RANK, ProgramInput, alternatives, available_equipment, generate
from src.services.training.library import load_library
from src.services.training.progression import next_load
from src.shared import notification_texts as texts
from src.shared.coaches import COACHES, DEFAULT_COACH
from src.shared.errors import InvalidRequestError, NotFoundError
from src.shared.plans import EQUIPMENT_PROGRAM, PROGRAM_CHAT

router = APIRouter(prefix="/api/v1/program", tags=["training"])


def program_input(profile: UserProfile) -> ProgramInput:
    return ProgramInput(
        coach=profile.coach or DEFAULT_COACH,
        goals=tuple(profile.goals or ()),
        level=profile.level or "new",
        days_per_week=profile.days_per_week or 3,
        session_minutes=profile.session_minutes or 45,
        place=profile.place or "home",
        equipment=frozenset(profile.equipment or {}),
        pain_areas=frozenset(profile.pain_areas or ()),
    )


def item_out(index: int, item: dict, loads: dict[str, tuple[float, int | None]]) -> ItemOut:
    ex = load_library().get(item["exercise"])
    last = loads.get(item["exercise"])
    return ItemOut(
        index=index,
        exercise=item["exercise"],
        name=ex.tr if ex else item["exercise"],
        kind=ex.kind if ex else "strength",
        sets=item["sets"],
        reps=item.get("reps"),
        seconds=item.get("seconds"),
        minutes=item.get("minutes"),
        zone=item.get("zone"),
        rest_s=item.get("rest_s", 0),
        loadable=bool(ex and ex.loadable),
        suggested_load_kg=next_load(*last) if last and ex and ex.loadable else None,
        cues=list(ex.cues) if ex else [],
    )


def session_out(s: ProgramSession, done: set[uuid.UUID], loads: dict) -> SessionOut:
    return SessionOut(
        session_id=s.session_id,
        scheduled_on=s.scheduled_on,
        day_type=s.day_type,
        title=s.title,
        minutes=s.minutes,
        note=s.note,
        done=s.session_id in done,
        items=[item_out(i, it, loads) for i, it in enumerate(s.items)],
    )


async def program_out(db, user_id: uuid.UUID) -> ProgramOut:
    program = await training_db.active_program(db, user_id)
    sessions = await training_db.sessions_of(db, program.program_id)
    done = await training_db.done_session_ids(db, user_id, [s.session_id for s in sessions])
    loads = await training_db.last_loads(db, user_id, {it["exercise"] for s in sessions for it in s.items})
    return ProgramOut(
        program_id=program.program_id,
        coach=program.coach,
        title=program.title,
        starts_on=program.starts_on,
        ends_on=program.ends_on,
        created_at=program.created_at,
        params=program.params,
        sessions=[session_out(s, done, loads) for s in sessions],
    )


@router.post("", response_model=ProgramOut, status_code=status.HTTP_201_CREATED)
async def create_program(user: CurrentUser, db: DbDep, start: date | None = None) -> ProgramOut:
    """Writes a new 4-week program from the profile (coach, goals, level, days, minutes, place,
    equipment, pain areas) and archives the previous one. Deterministic: no LLM."""
    profile = await profile_db.get_or_create(db, user.user_id)
    p = program_input(profile)
    if EQUIPMENT_PROGRAM not in (await member_entitlements(db, user.user_id)).features:
        p = replace(p, equipment=frozenset())  # free plan at home: bodyweight program (gym is unaffected)
    begin = start or datetime.now(UTC).date()
    month = [
        "Ocak",
        "Şubat",
        "Mart",
        "Nisan",
        "Mayıs",
        "Haziran",
        "Temmuz",
        "Ağustos",
        "Eylül",
        "Ekim",
        "Kasım",
        "Aralık",
    ]
    title = f"{month[begin.month - 1]} programı"
    params = {
        "coach": p.coach,
        "goals": list(p.goals),
        "level": p.level,
        "days_per_week": p.days_per_week,
        "session_minutes": p.session_minutes,
        "place": p.place,
        "equipment": sorted(p.equipment),
        "pain_areas_considered": bool(p.pain_areas),  # which areas is health data: not copied here
    }
    await training_db.create_program(
        db,
        user.user_id,
        coach=p.coach if p.coach in COACHES else DEFAULT_COACH,
        title=title,
        params=params,
        sessions=generate(p, begin),
    )
    coach = p.coach if p.coach in COACHES else DEFAULT_COACH
    await notification_db.notify(db, user.user_id, **texts.program_ready(COACHES[coach].name))
    return await program_out(db, user.user_id)


@router.get("", response_model=ProgramOut)
async def get_program(user: CurrentUser, db: DbDep) -> ProgramOut:
    """The active program; 404 when none was written yet."""
    return await program_out(db, user.user_id)


@router.patch("/sessions/{session_id}", response_model=SessionOut)
async def move_session(user: CurrentUser, db: DbDep, session_id: uuid.UUID, req: MoveIn) -> SessionOut:
    """Moves a training day; a session already on the target day swaps places with it."""
    s = await training_db.move_session(db, user.user_id, session_id, req.scheduled_on)
    done = await training_db.done_session_ids(db, user.user_id, [s.session_id])
    return session_out(s, done, await training_db.last_loads(db, user.user_id, {i["exercise"] for i in s.items}))


@router.get("/sessions/{session_id}/alternatives", response_model=list[AlternativeOut])
async def session_alternatives(user: CurrentUser, db: DbDep, session_id: uuid.UUID, index: int) -> list[AlternativeOut]:
    """Exercises of the same pattern that fit the user's equipment, level and pain areas."""
    (await member_entitlements(db, user.user_id)).require(PROGRAM_CHAT)  # 403 feature_locked on the free plan
    s = await training_db.own_session(db, user.user_id, session_id)
    if not 0 <= index < len(s.items):
        raise NotFoundError("Unknown item")
    p = program_input(await profile_db.get_or_create(db, user.user_id))
    options = alternatives(
        s.items[index]["exercise"],
        available_equipment(p.place, p.equipment),
        LEVEL_RANK.get(p.level, 1),
        p.pain_areas,
        exclude={i["exercise"] for i in s.items},
    )
    return [AlternativeOut(exercise=e.slug, name=e.tr, needs=sorted(e.needs), cues=list(e.cues)) for e in options]


@router.post("/sessions/{session_id}/swap", response_model=SessionOut)
async def swap_exercise(user: CurrentUser, db: DbDep, session_id: uuid.UUID, req: SwapIn) -> SessionOut:
    """Replaces one exercise with one of its alternatives; the dose of the slot is kept."""
    options = {a.exercise for a in await session_alternatives(user, db, session_id, req.index)}
    if req.exercise not in options:
        raise InvalidRequestError("Not a suitable alternative for this exercise")
    s = await training_db.own_session(db, user.user_id, session_id)
    old = dict(s.items[req.index])
    new_ex = load_library()[req.exercise]
    item = {**old, "exercise": req.exercise}
    if (new_ex.seconds is not None) != (old.get("seconds") is not None) or (new_ex.minutes is not None) != (
        old.get("minutes") is not None
    ):
        # timed <-> counted: take the new exercise's own dose
        item = {
            k: v
            for k, v in {
                "exercise": req.exercise,
                "sets": old["sets"],
                "reps": new_ex.reps,
                "seconds": new_ex.seconds,
                "minutes": new_ex.minutes,
                "zone": new_ex.zone,
                "rest_s": old.get("rest_s", 0),
            }.items()
            if v is not None
        }
    s = await training_db.replace_item(db, user.user_id, session_id, req.index, item)
    done = await training_db.done_session_ids(db, user.user_id, [s.session_id])
    return session_out(s, done, await training_db.last_loads(db, user.user_id, {i["exercise"] for i in s.items}))
