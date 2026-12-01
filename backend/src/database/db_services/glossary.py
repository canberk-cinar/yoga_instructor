"""Glossary persistence: replace all terms from the seed file, read them back as Terms."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import GlossaryAlias, GlossaryTerm, ReviewStatus
from src.services.glossary.bridge import Term, normalize


async def replace_all(session: AsyncSession, version: int, terms: list[Term]) -> dict[str, int]:
    """Make the tables mirror the seed file. Review status of existing terms is kept
    (a re-load must not erase a reviewer's approval); removed terms are deleted."""
    ids = [t.term_id for t in terms]
    removed = await session.execute(
        delete(GlossaryTerm).where(GlossaryTerm.term_id.not_in(ids)).returning(GlossaryTerm.term_id)
    )
    for t in terms:
        stmt = insert(GlossaryTerm).values(
            term_id=t.term_id,
            category=t.category,
            display_sanskrit=t.sanskrit,
            tr_name=t.tr_name,
            en_names=list(t.en_names),
            glossary_version=version,
        )
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=["term_id"],
                set_={
                    c: stmt.excluded[c]
                    for c in ("category", "display_sanskrit", "tr_name", "en_names", "glossary_version")
                },
            )
        )
    await session.execute(delete(GlossaryAlias))
    rows: dict[tuple[str, str], dict[str, str]] = {}
    for t in terms:
        for lang, alias in t.aliases:
            key = (normalize(alias), t.term_id)
            rows.setdefault(key, {"alias_norm": key[0], "term_id": t.term_id, "alias": alias, "lang": lang})
    if rows:
        await session.execute(insert(GlossaryAlias).values(list(rows.values())))
    result = {"terms": len(terms), "aliases": len(rows), "removed": len(list(removed.scalars()))}
    await session.commit()
    return result


async def load_terms(session: AsyncSession) -> list[Term]:
    """All non-rejected terms with their aliases. Pending terms are used: they only
    widen retrieval queries; nothing user-facing is shown from them."""
    terms = (
        await session.scalars(select(GlossaryTerm).where(GlossaryTerm.review_status != ReviewStatus.rejected))
    ).all()
    aliases: dict[str, list[tuple[str, str]]] = {}
    for a in (await session.scalars(select(GlossaryAlias))).all():
        aliases.setdefault(a.term_id, []).append((a.lang, a.alias))
    return [
        Term(
            term_id=t.term_id,
            category=t.category,
            tr_name=t.tr_name,
            en_names=tuple(t.en_names),
            sanskrit=t.display_sanskrit,
            aliases=tuple(sorted(aliases.get(t.term_id, []))),
        )
        for t in terms
    ]
