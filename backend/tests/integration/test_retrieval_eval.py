"""Evaluation runner on the fixture database (no copyrighted data)."""

import pytest
from sqlalchemy import text

from scripts.eval_retrieval import GoldItem, evaluate, path_index, resolve_grades
from src.config import get_settings
from src.database.db_services.chunk import ChunkFilters
from src.database.db_services.ingestion import get_source, upsert_source, write_document
from src.services.ingestion.chunkers import chunk_document
from src.services.ingestion.manifest import describe
from src.services.ingestion.pipeline import parse_document
from tests.fixtures.make_pdf import build_fixture_pdf

CAUTIONS = (("Fixturasana", "Cautions"), 2)


@pytest.fixture
async def session(test_database, tmp_path):
    from src.database.db import build_engine, build_sessionmaker

    settings = get_settings()
    data_dir = tmp_path / "data"
    pdf = data_dir / "1_Ayakta" / "046_Fixture_Pose.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(build_fixture_pdf())
    engine = build_engine(settings)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE chunk_assets, chunks, assets, documents, sources CASCADE"))
    src = describe(pdf, data_dir)
    doc = parse_document(src, asset_root=tmp_path / "storage", dpi=72)
    drafts, links = chunk_document(doc, "ev")
    sm = build_sessionmaker(engine)
    async with sm() as s:  # db_services writes commit
        await upsert_source(
            s,
            source_id="ev",
            title="T",
            collection="anatomy",
            license_spdx="LicenseRef-Test",
            attribution="A",
            publisher=None,
            authors=[],
            is_approved=False,
        )
        await write_document(s, await get_source(s, "ev"), src, doc, drafts, links)
    async with sm() as s:
        yield s
    await engine.dispose()


def item(qid, query, *relevant):
    return GoldItem(qid, "en", "safety", query, True, list(relevant))


async def test_paths_resolve_to_chunk_ids_and_unknown_paths_are_reported(session):
    index = await path_index(session)
    grades, missing = resolve_grades(item("q", "x", CAUTIONS, (("Nope", "Working"), 2)), index)
    assert len(grades) == 1 and missing == [("Nope", "Working")]


async def test_and_vs_any_semantics(session):
    gold = [
        item("a", "vertigo wall", CAUTIONS),
        item("b", "vertigo trampoline", CAUTIONS),  # one term the corpus does not contain
    ]
    all_ = await evaluate(session, gold, "lexical", ChunkFilters())
    any_ = await evaluate(session, gold, "lexical_any", ChunkFilters())
    assert all_["per_query"]["a"]["hit@10"] == 1.0
    assert all_["per_query"]["b"]["hit@10"] == 0.0  # AND: "trampoline" never matches
    assert any_["per_query"]["b"]["hit@10"] == 1.0  # OR: "vertigo" is enough
    assert all_["overall"]["hit@10"] == 0.5 and any_["overall"]["hit@10"] == 1.0
    assert [m["id"] for m in all_["no_hit_at_10"]] == ["b"]


async def test_filters_are_applied(session):
    gold = [item("a", "vertigo wall", CAUTIONS)]
    excluded = await evaluate(session, gold, "lexical", ChunkFilters(safety_critical=False))
    assert excluded["overall"]["hit@10"] == 0.0  # the relevant chunk is safety_critical


async def test_unknown_mode_is_rejected(session):
    with pytest.raises(ValueError, match="Unknown mode"):
        await evaluate(session, [item("a", "x", CAUTIONS)], "dense", ChunkFilters())
