import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.database.db import Base
from src.database.models.enums import ReviewStatus


class GlossaryTerm(Base):
    """A pose or concept with its names in Sanskrit / English / Turkish.

    Loaded from seeds/glossary.yaml (the file is the source of truth). Every term
    starts as `pending` until a yoga teacher reviews the Turkish names.
    """

    __tablename__ = "glossary"
    __table_args__ = (CheckConstraint("category IN ('asana', 'concept')", name="category_valid"),)

    term_id: Mapped[str] = mapped_column(Text, primary_key=True)  # e.g. "vrksasana"
    category: Mapped[str] = mapped_column(Text)
    display_sanskrit: Mapped[str | None] = mapped_column(Text)  # None for concepts
    tr_name: Mapped[str] = mapped_column(Text)
    en_names: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    risk_tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    review_status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status_t"), server_default=ReviewStatus.pending.value
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    glossary_version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class GlossaryAlias(Base):
    """One surface form of a term, as typed and normalized (lowercase, diacritics folded)."""

    __tablename__ = "glossary_aliases"
    __table_args__ = (
        # trigram index: ready for fuzzy matching of misspelled names (not used yet)
        Index(
            "ix_glossary_aliases_trgm",
            "alias_norm",
            postgresql_using="gin",
            postgresql_ops={"alias_norm": "gin_trgm_ops"},
        ),
    )

    alias_norm: Mapped[str] = mapped_column(Text, primary_key=True)
    term_id: Mapped[str] = mapped_column(
        ForeignKey("glossary.term_id", ondelete="CASCADE"), primary_key=True, index=True
    )
    alias: Mapped[str] = mapped_column(Text)  # as written in the seed file
    lang: Mapped[str] = mapped_column(Text)  # tr | en | sa
