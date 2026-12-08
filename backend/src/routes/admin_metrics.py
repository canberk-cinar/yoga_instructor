"""Admin: aggregated outcomes of chat turns and feedback."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.auth.dependencies import require_admin
from src.database.db_services import monitoring as monitoring_db
from src.routes.deps import DbDep
from src.schemas.feedback import MetricsOut
from src.shared.constants import MONITORING_RETENTION_DAYS

router = APIRouter(prefix="/api/v1/admin/metrics", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("", response_model=MetricsOut)
async def metrics(db: DbDep, days: Annotated[int, Query(ge=1, le=MONITORING_RETENTION_DAYS)] = 7) -> MetricsOut:
    return MetricsOut(**await monitoring_db.summary(db, days))
