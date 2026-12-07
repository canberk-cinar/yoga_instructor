"""Database writes: idempotency, superseding old versions, and the CLI end to end.

Uses the yoga_test database; every test starts from empty tables.
"""

import asyncio

import pytest
from sqlalchemy import func, select, text

from scripts import ingest as cli
from src.database.db_services.ingestion import get_source, upsert_source, write_document, write_markdown_document
from src.database.models import Asset, Chunk, ChunkAsset, DocStatus, Document, Source
from src.services.ingestion.chunkers import chunk_document
from src.services.ingestion.manifest import describe
from src.services.ingestion.markdown import chunk_markdown, parse_markdown
from src.services.ingestion.pipeline import parse_document
from src.shared.errors import NotFoundError
from tests.fixtures.make_pdf import build_fixture_pdf

SOURCE = {
    "source_id": "test-src",
    "title": "Test source",
    "collection": "anatomy",
    "license_spdx": "LicenseRef-Test",
    "attribution": "Test attribution",
    "publisher": None,
    "authors": [],
    "is_approved": False,
}


@pytest.fixture
async def session(test_database):
    from src.config import get_settings
    from src.database.db import build_engine, build_sessionmaker

    engine = build_engine(get_settings())
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE chunk_assets, chunks, assets, documents, sources CASCADE"))
    async with build_sessionmaker(engine)() as s:
        yield s
    await engine.dispose()


@pytest.fixture
def fixture_pdf(tmp_path):
    data_dir = tmp_path / "data"
    pdf = data_dir / "1_Ayakta" / "046_Fixture_Pose.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(build_fixture_pdf())
    return data_dir, pdf


async def _ingest(session, data_dir, pdf, tmp_path, content_sha=None):
    src = describe(pdf, data_dir)
    doc = parse_document(src, asset_root=tmp_path / "storage", dpi=72)
    if content_sha:
        doc.content_sha256 = content_sha  # simulate a new version of the file
    drafts, links = chunk_document(doc, SOURCE["source_id"])
    source = await get_source(session, SOURCE["source_id"])
    return await write_document(session, source, src, doc, drafts, links), drafts  # commits


async def _count(session, model, *where):
    # Own short transaction, so later `session.begin()` calls start cleanly.
    async with session.begin():
        return (await session.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def test_missing_source_is_a_clear_error(session):
    with pytest.raises(NotFoundError, match="seed-source"):
        await get_source(session, "nope")


async def test_write_document_creates_rows(session, fixture_pdf, tmp_path):
    await upsert_source(session, **SOURCE)  # commits
    result, _ = await _ingest(session, *fixture_pdf, tmp_path)

    assert (result.chunks, result.assets) == (3, 1)
    assert result.links == 3  # the figure illustrates the header + 2 sections
    async with session.begin():
        cautions = (await session.execute(select(Chunk).where(Chunk.section == "Cautions"))).scalar_one()
        asset = (await session.execute(select(Asset))).scalar_one()
        doc = (await session.execute(select(Document))).scalar_one()
    assert cautions.safety_critical and cautions.asana_sanskrit == "Fixturasana"
    assert asset.labels == ["Psoas major", "Tibialis anterior", "Soleus"]
    assert asset.figure_class == "pose_figure" and asset.user_visible is False
    assert doc.title == "Fixturasana (Fixture Pose)" and doc.book_page_start == 46


async def test_reingest_is_idempotent(session, fixture_pdf, tmp_path):
    await upsert_source(session, **SOURCE)  # commits
    await _ingest(session, *fixture_pdf, tmp_path)
    counts = [await _count(session, m) for m in (Document, Chunk, Asset, ChunkAsset)]
    await _ingest(session, *fixture_pdf, tmp_path)
    assert [await _count(session, m) for m in (Document, Chunk, Asset, ChunkAsset)] == counts


async def test_new_file_version_supersedes_the_old_one(session, fixture_pdf, tmp_path):
    await upsert_source(session, **SOURCE)  # commits
    first, drafts = await _ingest(session, *fixture_pdf, tmp_path)
    second, _ = await _ingest(session, *fixture_pdf, tmp_path, content_sha="f" * 64)

    assert second.superseded_documents == 1
    async with session.begin():
        statuses = dict((await session.execute(select(Document.document_id, Document.status))).all())
        # unchanged chunks keep their ids and move to the new version
        moved = (
            await session.execute(select(Chunk.document_id).where(Chunk.chunk_id == drafts[1].chunk_id))
        ).scalar_one()
    assert statuses[first.document_id] == DocStatus.superseded
    assert statuses[second.document_id] == DocStatus.active
    assert moved == second.document_id
    assert await _count(session, Chunk, Chunk.is_active.is_(True)) == 3


async def test_source_figures_can_never_be_user_visible(session, fixture_pdf, tmp_path):
    await upsert_source(session, **SOURCE)  # commits
    await _ingest(session, *fixture_pdf, tmp_path)
    with pytest.raises(Exception, match="ck_assets_source_not_visible"):
        async with session.begin():
            await session.execute(text("UPDATE assets SET user_visible = true"))


async def test_cli_seed_and_ingest_end_to_end(session, fixture_pdf, tmp_path, monkeypatch):
    from src.config import get_settings

    data_dir, pdf = fixture_pdf
    monkeypatch.setattr(get_settings(), "data_dir", data_dir)
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path / "storage")
    seed = [
        "seed-source",
        "--source-id",
        "cli-src",
        "--title",
        "T",
        "--collection",
        "anatomy",
        "--license",
        "LicenseRef-Test",
        "--attribution",
        "A",
    ]
    # The CLI calls asyncio.run(); run it in a worker thread, outside this test's event loop.
    run = lambda argv: asyncio.to_thread(cli.main, argv)  # noqa: E731
    assert await run(seed) == 0

    out = tmp_path / "ingest_out"
    assert await run(["ingest", str(pdf), "--source-id", "cli-src", "--dry-run", "--out", str(out), "--dpi", "72"]) == 0
    assert await _count(session, Chunk) == 0  # dry run wrote nothing
    assert (out / "1_Ayakta" / "046_Fixture_Pose.chunks.json").exists()

    assert await run(["ingest", str(pdf), "--source-id", "cli-src", "--out", str(out), "--dpi", "72"]) == 0
    assert await _count(session, Chunk) == 3
    assert list((tmp_path / "storage" / "assets").rglob("*.png"))
    async with session.begin():
        assert (await session.get(Source, "cli-src")).is_approved is False


MD = """---
chapter: 4
title: "How Safe Is Yoga?"
pages: [9, 10]
language: en
collection: anatomy
safety_critical: true
---

# How Safe Is Yoga?

Yoga is generally considered safe.

## Tips

Start slowly.
"""


async def test_write_markdown_is_idempotent_and_replaces_changed_sections(session, tmp_path):
    await upsert_source(session, **SOURCE)
    path = tmp_path / "04.md"

    async def write(text: str):
        path.write_text(text, encoding="utf-8")
        doc = parse_markdown(path, "health/04.md")
        source = await get_source(session, SOURCE["source_id"])
        return await write_markdown_document(session, source, doc, chunk_markdown(doc, source.source_id, "Book"))

    first = await write(MD)
    again = await write(MD)
    assert (first.chunks, again.document_id, again.deactivated_chunks) == (2, first.document_id, 0)
    assert await _count(session, Chunk) == 2

    changed = await write(MD.replace("Start slowly.", "Start slowly and learn the basics."))
    assert (changed.deactivated_chunks, changed.superseded_documents) == (1, 1)
    assert await _count(session, Chunk, Chunk.is_active.is_(True)) == 2
    assert await _count(session, Chunk, Chunk.is_active.is_(True), Chunk.safety_critical.is_(True)) == 2
    assert await _count(session, Document, Document.status == DocStatus.active) == 1
