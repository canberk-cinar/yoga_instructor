import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.db import Base
from src.database.models.enums import Collection, PostureGroup

if TYPE_CHECKING:
    from src.database.models.asset import Asset
    from src.database.models.document import Document


FTS_EXPRESSION = (
    "setweight(to_tsvector('english', coalesce(section, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(asana_sanskrit, '') || ' ' || "
    "coalesce(asana_en, '')), 'A') || "
    "setweight(to_tsvector('english', content), 'B')"
)


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_fts", "fts", postgresql_using="gin"),
        Index("ix_chunks_filter", "collection", "posture_group", "is_active"),
    )

    chunk_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)  # deterministic uuid5
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.document_id", ondelete="CASCADE"), index=True)
    parent_chunk_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chunks.chunk_id"), index=True)
    chunk_level: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    ordinal: Mapped[int] = mapped_column(Integer)

    # Denormalized filter/citation fields
    source_id: Mapped[str] = mapped_column(Text)
    collection: Mapped[Collection] = mapped_column(Enum(Collection, name="collection_t"))
    posture_group: Mapped[PostureGroup | None] = mapped_column(Enum(PostureGroup, name="posture_group_t"))
    asana_sanskrit: Mapped[str | None] = mapped_column(Text, index=True)
    asana_en: Mapped[str | None] = mapped_column(Text)
    variation: Mapped[str | None] = mapped_column(Text)
    section: Mapped[str | None] = mapped_column(Text)  # "Working", "Cautions", ...
    section_path: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    page_start: Mapped[int | None] = mapped_column(Integer)  # book page number
    page_end: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(Text, server_default="en")

    content: Mapped[str] = mapped_column(Text)
    content_for_embedding: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer)

    safety_critical: Mapped[bool] = mapped_column(Boolean, server_default="false")
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, server_default="{}")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    fts: Mapped[str] = mapped_column(TSVECTOR, Computed(FTS_EXPRESSION, persisted=True))

    document: Mapped[Document] = relationship(back_populates="chunks")
    assets: Mapped[list[Asset]] = relationship(secondary="chunk_assets", back_populates="chunks", viewonly=True)
