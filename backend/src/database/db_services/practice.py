"""Practice catalog for lesson planning, built from glossary terms + classification chunks."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Chunk, Document, GlossaryTerm
from src.services.glossary.bridge import normalize
from src.services.lessons.catalog import CLOSING, Practice, parse_level


async def load_catalog(db: AsyncSession) -> dict[str, Practice]:
    terms = (await db.execute(select(GlossaryTerm).where(GlossaryTerm.category == "asana"))).scalars().all()
    rows = (
        await db.execute(
            select(Chunk.chunk_id, Chunk.section_path, Chunk.content, Document.posture_group)
            .join(Document, Document.document_id == Chunk.document_id)
            .where(
                Chunk.is_active,
                func.cardinality(Chunk.section_path) == 2,
                Chunk.section_path[2].ilike("Classification%"),
            )
        )
    ).all()
    by_pose = {normalize(r.section_path[0]): r for r in rows}
    out = {}
    for t in terms:
        r = by_pose.get(normalize(t.display_sanskrit or ""))
        out[t.term_id] = Practice(
            t.term_id,
            t.display_sanskrit or t.term_id,
            t.tr_name,
            t.en_names[0] if t.en_names else t.term_id,
            parse_level(r.content) if r else None,
            frozenset(t.risk_tags),
            r.posture_group.value if r and r.posture_group else None,
            str(r.chunk_id) if r else None,
        )
    if CLOSING in out:  # "either very easy or very advanced": as a closing rest it is the easy one
        p = out[CLOSING]
        out[CLOSING] = Practice(
            p.term_id, p.sanskrit, p.tr_name, p.en_name, "beginner", p.tags, p.posture, p.citation_chunk_id
        )
    return out
