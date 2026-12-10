"""The exercise library (static per release)."""

from __future__ import annotations

from fastapi import APIRouter, Response

from src.schemas.training import ExerciseOut
from src.services.training.library import load_library

router = APIRouter(prefix="/api/v1/exercises", tags=["training"])


@router.get("", response_model=list[ExerciseOut])
async def list_exercises(response: Response) -> list[ExerciseOut]:
    response.headers["Cache-Control"] = "public, max-age=3600"
    return [
        ExerciseOut(
            slug=e.slug,
            tr=e.tr,
            en=e.en,
            pattern=e.pattern,
            kind=e.kind,
            needs=sorted(e.needs),
            level=e.level,
            cues=list(e.cues),
        )
        for e in load_library().values()
    ]
