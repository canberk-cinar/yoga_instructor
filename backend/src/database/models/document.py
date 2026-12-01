import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.db import Base
from src.database.models.enums import DocStatus, PostureGroup

if TYPE_CHECKING:
    from src.database.models.asset import Asset
    from src.database.models.chunk import Chunk
    from src.database.models.source import Source


class Document(Base):
    """A single source file (e.g. data/1_Ayakta/046_Vrksasana_Tree_Pose.pdf)."""

    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("source_id", "file_path", "content_sha256", "pipeline_version"),)

    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.source_id"), index=True)
    file_path: Mapped[str] = mapped_column(Text)  # relative to data_dir
    title: Mapped[str | None] = mapped_column(Text)
    posture_group: Mapped[PostureGroup | None] = mapped_column(Enum(PostureGroup, name="posture_group_t"))
    book_page_start: Mapped[int | None] = mapped_column(Integer)
    page_count: Mapped[int] = mapped_column(Integer)
    content_sha256: Mapped[str] = mapped_column(Text)
    pipeline_version: Mapped[str] = mapped_column(Text)
    parser: Mapped[str] = mapped_column(Text)
    status: Mapped[DocStatus] = mapped_column(
        Enum(DocStatus, name="doc_status_t"), server_default=DocStatus.active.value
    )
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    source: Mapped[Source] = relationship(back_populates="documents")
    chunks: Mapped[list[Chunk]] = relationship(back_populates="document")
    assets: Mapped[list[Asset]] = relationship(back_populates="document")
