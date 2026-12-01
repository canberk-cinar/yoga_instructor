from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    status: str  # "ok" | "degraded"
    database: bool
    extensions: dict[str, bool]
    migration_revision: str | None
    embedding_model: str | None = None  # loaded model tag; None = semantic search disabled
