from fastapi import APIRouter, Response, status
from sqlalchemy import text

from src.api.deps import EmbedderDep, SessionDep
from src.api.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])

REQUIRED_EXTENSIONS = ("pg_trgm", "unaccent", "vector")
OPTIONAL_EXTENSIONS: tuple[str, ...] = ()


@router.get("", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def ready(session: SessionDep, embedder: EmbedderDep, response: Response) -> ReadinessResponse:
    try:
        rows = await session.execute(text("SELECT extname FROM pg_extension"))
        installed = {r[0] for r in rows}
        rev = await session.execute(text("SELECT version_num FROM alembic_version"))
        revision = rev.scalar_one_or_none()
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="down", database=False, extensions={}, migration_revision=None,
            embedding_model=embedder.model_tag if embedder else None,
        )

    extensions = {e: e in installed for e in (*REQUIRED_EXTENSIONS, *OPTIONAL_EXTENSIONS)}
    ok = all(extensions[e] for e in REQUIRED_EXTENSIONS) and revision is not None
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ok" if ok else "degraded",
        database=True,
        extensions=extensions,
        migration_revision=revision,
        embedding_model=embedder.model_tag if embedder else None,
    )
