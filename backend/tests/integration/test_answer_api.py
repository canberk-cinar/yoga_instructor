"""POST /answer with the fake LLM and the hashing embedder on fixture data."""

import pytest
from sqlalchemy import text

from src.agents.shared.fake_llm import FakeLLMProvider
from src.agents.shared.llm_client import LLMRefusalError, LLMResult
from src.agents.shared.schemas import GroundedAnswer
from src.config import get_settings
from src.database.db_services.embedding import backfill
from src.database.db_services.ingestion import get_source, upsert_source, write_document
from src.services.ingestion.chunkers import chunk_document
from src.services.ingestion.manifest import describe
from src.services.ingestion.pipeline import parse_document
from tests.fixtures.fake_embedder import HashingEmbedder
from tests.fixtures.make_pdf import build_fixture_pdf


@pytest.fixture(scope="module")
async def seeded(test_database, tmp_path_factory):
    from src.database.db import build_engine, build_sessionmaker

    tmp = tmp_path_factory.mktemp("ans")
    pdf = tmp / "data" / "1_Ayakta" / "046_Fixture_Pose.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(build_fixture_pdf())
    engine = build_engine(get_settings())
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE chunk_embeddings, chunk_assets, chunks, assets, documents, sources CASCADE"))
    src = describe(pdf, tmp / "data")
    doc = parse_document(src, asset_root=tmp / "storage", dpi=72)
    drafts, links = chunk_document(doc, "ans")
    sm = build_sessionmaker(engine)
    async with sm() as s:  # db_services writes commit
        await upsert_source(
            s,
            source_id="ans",
            title="T",
            collection="anatomy",
            license_spdx="LicenseRef-Test",
            attribution="A",
            publisher=None,
            authors=[],
            is_approved=False,
        )
        await write_document(s, await get_source(s, "ans"), src, doc, drafts, links)
    await backfill(HashingEmbedder(), batch_size=4, progress=False)
    yield
    await engine.dispose()


@pytest.fixture
def app_state(client):
    app = client._transport.app
    yield app.state
    app.state.llm = app.state.embedder = app.state.bridge = None


@pytest.fixture
def admin():
    return {"X-Admin-Token": get_settings().admin_token.get_secret_value()}


async def test_answer_cites_retrieved_chunks(client, seeded, app_state, admin):
    app_state.llm, app_state.embedder = FakeLLMProvider(max_claims=1), HashingEmbedder()
    r = await client.post("/api/v1/answer", json={"question": "vertigo near a wall", "n_sources": 3}, headers=admin)
    assert r.status_code == 200
    body = r.json()
    assert body["answerable"] is True and body["abstain_reason"] is None
    (claim,) = body["claims"]
    top = body["sources"][0]
    assert top["section_path"] == ["Fixturasana", "Cautions"] and top["cited"] is True
    assert claim["chunk_ids"] == [top["chunk_id"]]
    assert body["cites_safety_content"] is True  # Cautions is safety-critical
    assert body["model"] == "fake-strong"


async def test_answer_without_matching_sources_abstains_without_calling_the_llm(client, seeded, app_state, admin):
    fake = FakeLLMProvider()
    app_state.llm, app_state.embedder = fake, HashingEmbedder()
    r = await client.post("/api/v1/answer", json={"question": "x", "filters": {"asana": "nope"}}, headers=admin)
    assert r.json()["abstain_reason"] == "no_sources" and r.json()["answerable"] is False
    assert fake.calls == []


async def test_invented_citations_lead_to_abstention(client, seeded, app_state, admin):
    class Inventor(FakeLLMProvider):
        async def generate_structured(self, **kw):
            parsed = GroundedAnswer(answerable=True, claims=[{"text": "made up", "source_ids": ["S42"]}])
            return LLMResult(parsed=parsed, model="inventor")

    app_state.llm, app_state.embedder = Inventor(), HashingEmbedder()
    body = (await client.post("/api/v1/answer", json={"question": "vertigo"}, headers=admin)).json()
    assert body["answerable"] is False and body["abstain_reason"] == "no_supported_claims"
    assert (body["dropped_claims"], body["dropped_citations"]) == (1, 1)


async def test_refusal_is_an_abstention_not_an_error(client, seeded, app_state, admin):
    class Refuser(FakeLLMProvider):
        async def generate_structured(self, **kw):
            raise LLMRefusalError("declined", "bio")

    app_state.llm, app_state.embedder = Refuser(), HashingEmbedder()
    body = (await client.post("/api/v1/answer", json={"question": "vertigo"}, headers=admin)).json()
    assert body["abstain_reason"] == "refused" and body["claims"] == []


@pytest.mark.parametrize("missing", ["llm", "embedder"])
async def test_answer_requires_llm_and_embedder(client, seeded, app_state, admin, missing):
    app_state.llm = None if missing == "llm" else FakeLLMProvider()
    app_state.embedder = None if missing == "embedder" else HashingEmbedder()
    r = await client.post("/api/v1/answer", json={"question": "vertigo"}, headers=admin)
    assert r.status_code == 503 and "disabled" in r.json()["detail"]
