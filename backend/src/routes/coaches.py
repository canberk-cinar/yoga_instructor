"""The coach catalog for the coach picker."""

from __future__ import annotations

from fastapi import APIRouter

from src.database.db_services import coach as coach_db
from src.routes.deps import DbDep
from src.schemas.coach import CoachOut
from src.shared.coaches import COACHES

router = APIRouter(prefix="/api/v1/coaches", tags=["coaches"])


@router.get("", response_model=list[CoachOut])
async def list_coaches(db: DbDep) -> list[CoachOut]:
    ready = await coach_db.ready_domains(db)
    return [
        CoachOut(
            slug=c.slug,
            name=c.name,
            focus=c.focus,
            description=c.description,
            ready=c.domain in ready,
            personal_health=c.personal_health,
            lesson_plans=c.lesson_plans,
        )
        for c in COACHES.values()
    ]
