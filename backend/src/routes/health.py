from fastapi import APIRouter, Response, status

from src.database.db_services import health as health_db
from src.routes.deps import DbDep, EmbedderDep
from src.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(prefix="/api/v1/health", tags=["health"])

REQUIRED_EXTENSIONS = ("pg_trgm", "unaccent", "vector")
OPTIONAL_EXTENSIONS: tuple[str, ...] = ()


@router.get("", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def ready(db: DbDep, embedder: EmbedderDep, response: Response) -> ReadinessResponse:
    try:
        installed, revision = await health_db.probe(db)
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadinessResponse(
            status="down",
            database=False,
            extensions={},
            migration_revision=None,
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
