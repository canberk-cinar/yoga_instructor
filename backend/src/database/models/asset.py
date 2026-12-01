import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.db import Base
from src.database.models.enums import AssetKind, ChunkAssetRole

if TYPE_CHECKING:
    from src.database.models.chunk import Chunk
    from src.database.models.document import Document


class Asset(Base):
    """Figure metadata. The file itself lives on disk at settings.storage_dir / storage_path."""

    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("kind", "sha256"),
        # Public product: source figures must never be shown to end users
        CheckConstraint("kind <> 'source_figure' OR user_visible = false", name="source_not_visible"),
        CheckConstraint(
            "figure_class IS NULL OR figure_class IN ('pose_figure', 'info_figure', 'decorative')",
            name="figure_class_valid",
        ),
        Index("ix_assets_labels", "labels", postgresql_using="gin"),
    )

    asset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[AssetKind] = mapped_column(Enum(AssetKind, name="asset_kind_t"))
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.document_id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int | None] = mapped_column(Integer)  # book page number
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # {x0, y0, x1, y1} PDF pt
    storage_path: Mapped[str] = mapped_column(Text)  # relative to storage_dir
    mime: Mapped[str] = mapped_column(Text, server_default="image/png")
    sha256: Mapped[str] = mapped_column(Text)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    dpi: Mapped[int | None] = mapped_column(Integer)

    labels: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")  # muscle labels from the figure
    caption: Mapped[str | None] = mapped_column(Text)
    figure_class: Mapped[str | None] = mapped_column(Text)
    asana_sanskrit: Mapped[str | None] = mapped_column(Text, index=True)
    variation: Mapped[str | None] = mapped_column(Text)

    user_visible: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[Document | None] = relationship(back_populates="assets")
    chunks: Mapped[list[Chunk]] = relationship(secondary="chunk_assets", back_populates="assets", viewonly=True)


class ChunkAsset(Base):
    __tablename__ = "chunk_assets"

    chunk_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chunks.chunk_id", ondelete="CASCADE"), primary_key=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.asset_id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[ChunkAssetRole] = mapped_column(Enum(ChunkAssetRole, name="chunk_asset_role_t"))
