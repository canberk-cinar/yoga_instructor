"""Programs, sessions and workout logs. Generation itself is pure (services/training/generator.py)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Program, ProgramSession, WorkoutLog
from src.services.training.generator import GENERATOR_VERSION, SessionDraft
from src.shared.errors import ConflictError, NotFoundError


class NoProgram(NotFoundError):
    """The user has no active program yet."""


async def create_program(
    db: AsyncSession, user_id: uuid.UUID, *, coach: str, title: str, params: dict, sessions: list[SessionDraft]
) -> Program:
    """Archives the active program and stores the new one with its sessions, in one transaction. Commits."""
    if not sessions:
        raise ConflictError("The generator produced no sessions for this profile")
    await db.execute(
        update(Program).where(Program.user_id == user_id, Program.status == "active").values(status="archived")
    )
    program = Program(
        user_id=user_id,
        coach=coach,
        title=title,
        starts_on=sessions[0].scheduled_on,
        ends_on=sessions[-1].scheduled_on,
        params=params,
        generator_version=GENERATOR_VERSION,
    )
    db.add(program)
    await db.flush()
    db.add_all(
        ProgramSession(
            program_id=program.program_id,
            scheduled_on=s.scheduled_on,
            day_type=s.day_type,
            title=s.title,
            minutes=s.minutes,
            note=s.note,
            items=[i.as_dict() for i in s.items],
        )
        for s in sessions
    )
    await db.commit()
    return program


async def active_program(db: AsyncSession, user_id: uuid.UUID) -> Program:
    program = await db.scalar(select(Program).where(Program.user_id == user_id, Program.status == "active"))
    if program is None:
        raise NoProgram("No program yet: create one first")
    return program


async def sessions_of(db: AsyncSession, program_id: uuid.UUID) -> list[ProgramSession]:
    rows = await db.scalars(
        select(ProgramSession).where(ProgramSession.program_id == program_id).order_by(ProgramSession.scheduled_on)
    )
    return list(rows.all())


async def own_session(db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID) -> ProgramSession:
    """The session if it belongs to the user's active program; otherwise 404 (no existence leak)."""
    row = await db.scalar(
        select(ProgramSession)
        .join(Program, Program.program_id == ProgramSession.program_id)
        .where(ProgramSession.session_id == session_id, Program.user_id == user_id, Program.status == "active")
    )
    if row is None:
        raise NotFoundError("Unknown session")
    return row


async def move_session(db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID, to: date) -> ProgramSession:
    """Moves a session to another day of the program; a session already on that day swaps places. Commits."""
    session = await own_session(db, user_id, session_id)
    program = await db.get(Program, session.program_id)
    assert program is not None
    if not (program.starts_on <= to <= program.ends_on):
        raise ConflictError("The new day must be inside the program")
    other = await db.scalar(
        select(ProgramSession).where(
            ProgramSession.program_id == session.program_id,
            ProgramSession.scheduled_on == to,
            ProgramSession.session_id != session.session_id,
        )
    )
    if other is not None:
        other.scheduled_on = session.scheduled_on
    session.scheduled_on = to
    await db.commit()
    await db.refresh(session)
    return session


async def replace_item(
    db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID, index: int, new_item: dict
) -> ProgramSession:
    """Swaps one exercise of a session (the caller checked the new one is suitable). Commits."""
    session = await own_session(db, user_id, session_id)
    items = list(session.items)
    if not 0 <= index < len(items):
        raise NotFoundError("Unknown item")
    items[index] = new_item
    session.items = items  # reassign: JSONB is not mutation-tracked
    await db.commit()
    await db.refresh(session)
    return session


async def drop_item(db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID, index: int) -> None:
    """Removes one exercise (no safe alternative exists). Commits."""
    session = await own_session(db, user_id, session_id)
    session.items = [it for i, it in enumerate(session.items) if i != index]
    await db.commit()


async def log_workout(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    session_id: uuid.UUID | None,
    started_at: datetime,
    finished_at: datetime,
    sets: list[dict],
) -> WorkoutLog:
    """Commits."""
    if session_id is not None:
        await own_session(db, user_id, session_id)
    row = WorkoutLog(user_id=user_id, session_id=session_id, started_at=started_at, finished_at=finished_at, sets=sets)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def own_workout(db: AsyncSession, user_id: uuid.UUID, log_id: uuid.UUID) -> WorkoutLog:
    row = await db.get(WorkoutLog, log_id)
    if row is None or row.user_id != user_id:
        raise NotFoundError("Unknown workout")
    return row


async def review_workout(
    db: AsyncSession, user_id: uuid.UUID, log_id: uuid.UUID, *, rpe: int, mood: str | None, pain_areas: list[str]
) -> WorkoutLog:
    """Stores the after-workout answers (the caller checked consent for pain areas). Commits."""
    row = await own_workout(db, user_id, log_id)
    row.rpe, row.mood, row.pain_areas = rpe, mood, pain_areas
    await db.commit()
    await db.refresh(row)
    return row


async def previous_logs(db: AsyncSession, user_id: uuid.UUID, before: datetime, limit: int = 200) -> list[WorkoutLog]:
    rows = await db.scalars(
        select(WorkoutLog)
        .where(WorkoutLog.user_id == user_id, WorkoutLog.finished_at < before)
        .order_by(WorkoutLog.finished_at.desc())
        .limit(limit)
    )
    return list(rows.all())


async def last_loads(db: AsyncSession, user_id: uuid.UUID, exercises: set[str]) -> dict[str, tuple[float, int | None]]:
    """For each exercise: (heaviest load in its latest logged workout, that workout's RPE)."""
    out: dict[str, tuple[float, int | None]] = {}
    latest = await db.scalars(
        select(WorkoutLog).where(WorkoutLog.user_id == user_id).order_by(WorkoutLog.finished_at.desc()).limit(100)
    )
    for log in latest.all():
        for s in log.sets:
            ex, load = s.get("exercise"), s.get("load_kg")
            if ex in exercises and ex not in out and load:
                best = max(float(x.get("load_kg") or 0) for x in log.sets if x.get("exercise") == ex)
                out[ex] = (best, log.rpe)
        if len(out) == len(exercises):
            break
    return out


async def done_session_ids(db: AsyncSession, user_id: uuid.UUID, session_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not session_ids:
        return set()
    rows = await db.scalars(
        select(WorkoutLog.session_id).where(WorkoutLog.user_id == user_id, WorkoutLog.session_id.in_(session_ids))
    )
    return {r for r in rows.all() if r is not None}


async def workout_days(db: AsyncSession, user_id: uuid.UUID, since: date) -> set[date]:
    """Days (UTC) with at least one logged workout since `since`."""
    rows = await db.scalars(
        select(func.date(WorkoutLog.finished_at)).where(
            WorkoutLog.user_id == user_id, func.date(WorkoutLog.finished_at) >= since
        )
    )
    return set(rows.all())
