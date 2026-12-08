"""Feedback on replies and reports of pain / discomfort (signed-in users).

Nothing links a stored row to the user: see database/models/monitoring.py.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from src.auth.dependencies import CurrentUser
from src.database.db_services import monitoring as monitoring_db
from src.routes.deps import DbDep
from src.schemas.feedback import FeedbackIn, FeedbackOut
from src.services.rate_limit import limiter
from src.shared.constants import DISCOMFORT_ADVICE

router = APIRouter(prefix="/api/v1/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=201)
@limiter.limit("30/minute")
async def send_feedback(request: Request, user: CurrentUser, db: DbDep, req: FeedbackIn) -> FeedbackOut:
    await monitoring_db.save_feedback(
        db,
        turn_id=req.turn_id,
        kind=req.kind,
        reason=req.reason,
        body_area=req.body_area,
        severity=req.severity,
    )
    advice = DISCOMFORT_ADVICE[req.severity][req.language] if req.kind == "discomfort" and req.severity else None
    return FeedbackOut(advice=advice)
