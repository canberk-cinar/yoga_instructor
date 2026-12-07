"""Embedding storage, backfill, vector search, API and eval with a fake embedder."""

import pytest
from sqlalchemy import text

from scripts.eval_retrieval import GoldItem, evaluate
from src.config import get_settings
from src.database.db_services import chunk as chunk_repo
from src.database.db_services.chunk import ChunkFilters
from src.database.db_services.embedding import backfill, coverage, missing_chunks
from src.database.db_services.ingestion import get_source, upsert_source, write_document
from src.database.models import Collection
from src.services.ingestion.chunkers import chunk_document
from src.services.ingestion.manifest import describe
from src.services.ingestion.pipeline import parse_document
from tests.fixtures.fake_embedder import HashingEmbedder
from tests.fixtures.make_pdf import build_fixture_pdf


@pytest.fixture(scope="module")
async def db(test_database, tmp_path_factory):
    from src.database.db import build_engine, build_sessionmaker

    tmp = tmp_path_factory.mktemp("sem")
    pdf = tmp / "data" / "1_Ayakta" / "046_Fixture_Pose.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(build_fixture_pdf())
    engine = build_engine(get_settings())
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE chunk_embeddings, chunk_assets, chunks, assets, documents, sources CASCADE"))
    src = describe(pdf, tmp / "data")
    doc = parse_document(src, asset_root=tmp / "storage", dpi=72)
    drafts, links = chunk_document(doc, "sem")
    sm = build_sessionmaker(engine)
    async with sm() as s:  # db_services writes commit
        await upsert_source(
            s,
            source_id="sem",
            title="T",
            collection="anatomy",
            license_spdx="LicenseRef-Test",
            attribution="A",
            publisher=None,
            authors=[],
            is_approved=False,
        )
        await write_document(s, await get_source(s, "sem"), src, doc, drafts, links)
    embedder = HashingEmbedder()
    first = await backfill(embedder, batch_size=2, progress=False)
    yield {"sm": sm, "embedder": embedder, "first": first}
    await engine.dispose()


async def test_backfill_embeds_every_active_chunk_and_resumes(db):
    assert db["first"]["embedded"] == 3
    again = await backfill(db["embedder"], batch_size=2, progress=False)
    assert again["embedded"] == 0  # nothing missing: resumable / idempotent
    async with db["sm"]() as s:
        cov = await coverage(s, "fake-hash")
    assert cov["active_chunks"] == cov["embedded_active_chunks"] == 3


async def test_vector_search_ranks_by_cosine_and_applies_filters(db):
    q = db["embedder"].embed_query("people with vertigo near a wall")
    async with db["sm"]() as s:
        hits = await chunk_repo.vector_search(s, q, "fake-hash", ChunkFilters(), top_k=3)
        none = await chunk_repo.vector_search(
            s, q, "fake-hash", ChunkFilters(safety_critical=True, asana="nope"), top_k=3
        )
        other_model = await chunk_repo.vector_search(s, q, "other-model", ChunkFilters(), top_k=3)
    assert hits[0].chunk.section == "Cautions"
    assert hits[0].score > hits[1].score
    assert 0.0 < hits[0].score <= 1.0001
    assert none == [] and other_model == []  # filters and model tag are respected


async def test_api_semantic_search(db, client, admin):
    app = client._transport.app
    app.state.embedder = db["embedder"]
    try:
        r = await client.post(
            "/api/v1/search", json={"query": "vertigo wall", "mode": "semantic", "top_k": 2}, headers=admin
        )
    finally:
        app.state.embedder = None
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "semantic"
    assert body["hits"][0]["chunk"]["section"] == "Cautions"
    assert body["hits"][0]["parent"]["section_path"] == ["Fixturasana"]


async def test_api_semantic_search_without_model_is_503(db, client, admin):
    r = await client.post("/api/v1/search", json={"query": "x", "mode": "semantic"}, headers=admin)
    assert r.status_code == 503
    assert "disabled" in r.json()["detail"]


async def test_eval_semantic_mode(db):
    gold = [GoldItem("a", "en", "safety", "vertigo near a wall", True, [(("Fixturasana", "Cautions"), 2)])]
    async with db["sm"]() as s:
        report = await evaluate(s, gold, "semantic", ChunkFilters(), embedder=db["embedder"])
        with pytest.raises(ValueError, match="needs an embedding provider"):
            await evaluate(s, gold, "semantic", ChunkFilters())
    assert report["overall"]["hit@10"] == 1.0


async def test_hybrid_path(db):
    from src.database.db_services.search import retrieve

    async with db["sm"]() as s:
        hybrid = await retrieve(s, "hybrid", "vertigo wall", ChunkFilters(), top_k=3, embedder=db["embedder"])
    assert hybrid[0].chunk.section == "Cautions"  # found by both legs


async def test_backfill_reports_oversize_chunks_instead_of_truncating(db):
    strict = HashingEmbedder()
    strict.model_tag = "fake-strict"
    async with db["sm"]() as s:
        texts = [text for _, text in await missing_chunks(s, strict.model_tag, None)]
    strict.max_words = 0
    strict.max_words = max(strict.oversize(texts).values()) - 1  # exactly the longest chunk is over the limit
    result = await backfill(strict, batch_size=2, progress=False)
    assert result["too_long"] and all(item["tokens"] > strict.max_words for item in result["too_long"])
    assert result["embedded"] + len(result["too_long"]) == 3
    async with db["sm"]() as s:
        assert (await coverage(s, "fake-strict"))["embedded_active_chunks"] == result["embedded"]


async def test_collection_filter(db):
    q = db["embedder"].embed_query("vertigo")
    async with db["sm"]() as s:
        health = ChunkFilters(collection=Collection.health_evidence)
        assert await chunk_repo.vector_search(s, q, "fake-hash", health, top_k=3) == []
