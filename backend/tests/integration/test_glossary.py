"""Glossary tables and the bridge in the search API (fixture data)."""

import pytest
from sqlalchemy import select, text, update

from src.config import get_settings
from src.database.db_services import glossary as glossary_repo
from src.database.models import GlossaryTerm, ReviewStatus
from src.services.glossary.bridge import QueryBridge
from src.services.glossary.loader import terms_from_dict

SEED = {
    "version": 1,
    "terms": [
        {
            "id": "fixturasana",
            "category": "asana",
            "sanskrit": "Fixturasana",
            "en": ["Fixture Pose"],
            "tr": "Deneme Pozu",
        },
        {"id": "c_vertigo", "category": "concept", "en": ["vertigo"], "tr": "baş dönmesi"},
    ],
}


@pytest.fixture
async def sm(test_database):
    from src.database.db import build_engine, build_sessionmaker

    engine = build_engine(get_settings())
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE glossary, glossary_aliases CASCADE"))
    yield build_sessionmaker(engine)
    await engine.dispose()


async def test_load_is_idempotent_and_keeps_review_status(sm):
    version, terms = terms_from_dict(SEED)
    async with sm() as s:
        first = await glossary_repo.replace_all(s, version, terms)
    async with sm() as s, s.begin():
        await s.execute(
            update(GlossaryTerm)
            .where(GlossaryTerm.term_id == "fixturasana")
            .values(review_status=ReviewStatus.approved)
        )
    async with sm() as s:
        second = await glossary_repo.replace_all(s, version, terms)
    async with sm() as s:
        status = await s.scalar(select(GlossaryTerm.review_status).where(GlossaryTerm.term_id == "fixturasana"))
        loaded = await glossary_repo.load_terms(s)
    assert first == second == {"terms": 2, "aliases": second["aliases"], "removed": 0}
    assert status == ReviewStatus.approved  # a re-load does not erase a review
    assert {t.term_id for t in loaded} == {"fixturasana", "c_vertigo"}


async def test_rejected_terms_are_not_used_and_removed_terms_are_deleted(sm):
    version, terms = terms_from_dict(SEED)
    async with sm() as s:
        await glossary_repo.replace_all(s, version, terms)
    async with sm() as s, s.begin():
        await s.execute(
            update(GlossaryTerm).where(GlossaryTerm.term_id == "c_vertigo").values(review_status=ReviewStatus.rejected)
        )
    async with sm() as s:
        assert {t.term_id for t in await glossary_repo.load_terms(s)} == {"fixturasana"}
    async with sm() as s:
        out = await glossary_repo.replace_all(s, version, terms[:1])
    assert out["removed"] == 1


async def test_api_search_reports_expansion(client, sm):
    """Uses the semantic-search module's fixture data if present; only checks the contract."""
    from tests.fixtures.fake_embedder import HashingEmbedder

    _, terms = terms_from_dict(SEED)
    app = client._transport.app
    app.state.embedder, app.state.bridge = HashingEmbedder(), QueryBridge(terms)
    admin = {"X-Admin-Token": get_settings().admin_token.get_secret_value()}
    try:
        sem = await client.post(
            "/api/v1/search", json={"query": "Deneme pozunda baş dönmesi", "mode": "semantic"}, headers=admin
        )
        off = await client.post(
            "/api/v1/search",
            json={"query": "Deneme pozunda baş dönmesi", "mode": "semantic", "use_glossary": False},
            headers=admin,
        )
        lex = await client.post("/api/v1/search", json={"query": "Deneme pozunda", "mode": "lexical"}, headers=admin)
    finally:
        app.state.embedder = app.state.bridge = None
    assert sem.status_code == 200
    assert sem.json()["expanded_query"] == "Deneme pozunda baş dönmesi (Fixturasana; Fixture Pose; vertigo)"
    assert sem.json()["matched_terms"] == ["fixturasana", "c_vertigo"]
    assert off.json()["expanded_query"] is None
    assert lex.json()["expanded_query"] is None  # never expanded with AND semantics
