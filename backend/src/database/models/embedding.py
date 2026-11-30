import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base

EMBEDDING_DIM = 1024


class ChunkEmbedding(Base):
    """One vector per (chunk, model). Several models can coexist side by side,
    which lets a new model be evaluated before switching to it."""

    __tablename__ = "chunk_embeddings"
    __table_args__ = (
        # HNSW: approximate nearest neighbour graph. Cosine ops because the
        # vectors are L2-normalized. m / ef_construction are pgvector defaults
        # written out so a change is visible in a migration.
        Index(
            "ix_chunk_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    chunk_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("chunks.chunk_id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(Text, primary_key=True)  # e.g. "bge-m3-bf16"
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
