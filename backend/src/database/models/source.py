from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.db import Base
from src.database.models.enums import Collection

if TYPE_CHECKING:
    from src.database.models.document import Document


class Source(Base):
    __tablename__ = "sources"

    source_id: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    collection: Mapped[Collection] = mapped_column(Enum(Collection, name="collection_t"))
    license_spdx: Mapped[str] = mapped_column(Text)
    attribution: Mapped[str] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(Text)
    authors: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    # Which coach may cite this source (shared/coaches.py): yoga | strength | running | nutrition.
    domain: Mapped[str] = mapped_column(Text, server_default="yoga", index=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    documents: Mapped[list[Document]] = relationship(back_populates="source")
