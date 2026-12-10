"""The "Bugün" screen in one call: today's session, the week strip, streak and progress."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter

from src.auth.dependencies import CurrentUser
from src.database.db_services import profile as profile_db
from src.database.db_services import training as training_db
from src.routes.deps import DbDep
from src.routes.program import session_out
from src.schemas.training import DayOut, TodayOut

router = APIRouter(prefix="/api/v1/today", tags=["training"])


def streak(days: set[date], today: date) -> int:
    """Consecutive days with a workout, ending today; a streak that ended yesterday still counts."""
    cursor = today if today in days else today - timedelta(days=1)
    n = 0
    while cursor in days:
        n += 1
        cursor -= timedelta(days=1)
    return n


@router.get("", response_model=TodayOut)
async def today(user: CurrentUser, db: DbDep, on: date | None = None) -> TodayOut:
    day = on or datetime.now(UTC).date()
    profile = await profile_db.get_or_create(db, user.user_id)
    workout_days = await training_db.workout_days(db, user.user_id, since=day - timedelta(days=60))
    monday = day - timedelta(days=day.weekday())
    try:
        program = await training_db.active_program(db, user.user_id)
    except training_db.NoProgram:
        empty = [
            DayOut(date=monday + timedelta(days=i), day_type="rest", title="", status="rest", session_id=None)
            for i in range(7)
        ]
        return TodayOut(
            date=day, coach=profile.coach, has_program=False, session=None, week=empty, week_done=0, week_planned=0,
            program_day=0, program_total=0, streak_days=streak(workout_days, day),
        )  # fmt: skip

    sessions = await training_db.sessions_of(db, program.program_id)
    done = await training_db.done_session_ids(db, user.user_id, [s.session_id for s in sessions])
    by_day = {s.scheduled_on: s for s in sessions}
    week: list[DayOut] = []
    for i in range(7):
        d = monday + timedelta(days=i)
        s = by_day.get(d)
        if s is None:
            week.append(DayOut(date=d, day_type="rest", title="Dinlenme", status="rest", session_id=None))
            continue
        state = "done" if s.session_id in done else "today" if d == day else "missed" if d < day else "planned"
        week.append(DayOut(date=d, day_type=s.day_type, title=s.title, status=state, session_id=s.session_id))
    todays = by_day.get(day)
    loads = await training_db.last_loads(db, user.user_id, {i["exercise"] for i in todays.items}) if todays else {}
    return TodayOut(
        date=day,
        coach=program.coach,
        has_program=True,
        session=session_out(todays, done, loads) if todays else None,
        week=week,
        week_done=sum(1 for w in week if w.status == "done"),
        week_planned=sum(1 for w in week if w.status != "rest"),
        program_day=sum(1 for s in sessions if s.scheduled_on <= day),
        program_total=len(sessions),
        streak_days=streak(workout_days, day),
    )
