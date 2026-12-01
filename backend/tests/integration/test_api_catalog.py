"""Read API + search over a database seeded from the fixture PDF."""

import uuid

import pytest
from sqlalchemy import text

from src.config import get_settings
from src.database.db_services.ingestion import get_source, upsert_source, write_document
from src.services.asset_files import resolve_file
from src.services.ingestion.chunkers import chunk_document
from src.services.ingestion.manifest import describe
from src.services.ingestion.pipeline import parse_document
from tests.fixtures.make_pdf import build_fixture_pdf

MISSING = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(scope="module")
async def seeded(test_database, tmp_path_factory):
    """Ingest the fixture PDF once for this module; storage_dir points at a temp dir."""
    from src.database.db import build_engine, build_sessionmaker

    settings = get_settings()
    tmp = tmp_path_factory.mktemp("api")
    data_dir, storage = tmp / "data", tmp / "storage"
    pdf = data_dir / "1_Ayakta" / "046_Fixture_Pose.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(build_fixture_pdf())
    old_storage, settings.storage_dir = settings.storage_dir, storage

    engine = build_engine(settings)
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE chunk_assets, chunks, assets, documents, sources CASCADE"))
    src = describe(pdf, data_dir)
    doc = parse_document(src, asset_root=storage, dpi=72)
    drafts, links = chunk_document(doc, "api-src")
    async with build_sessionmaker(engine)() as session:  # db_services writes commit
        await upsert_source(
            session,
            source_id="api-src",
            title="T",
            collection="anatomy",
            license_spdx="LicenseRef-Test",
            attribution="A",
            publisher=None,
            authors=[],
            is_approved=False,
        )
        result = await write_document(session, await get_source(session, "api-src"), src, doc, drafts, links)
    await engine.dispose()
    yield {"document_id": str(result.document_id), "drafts": drafts}
    settings.storage_dir = old_storage


@pytest.fixture
def admin():
    return {"X-Admin-Token": get_settings().admin_token.get_secret_value()}


# --- auth: every read endpoint is admin-only ---------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/documents"),
        ("GET", f"/api/v1/documents/{MISSING}"),
        ("GET", "/api/v1/chunks"),
        ("GET", f"/api/v1/chunks/{MISSING}"),
        ("GET", f"/api/v1/assets/{MISSING}"),
        ("GET", f"/api/v1/assets/{MISSING}/file"),
        ("POST", "/api/v1/search"),
    ],
)
async def test_endpoints_require_admin_token(client, method, path):
    r = await client.request(method, path, json={"query": "x"} if method == "POST" else None)
    assert r.status_code == 401
    assert r.json() == {"detail": "Missing or invalid admin token"}


@pytest.mark.parametrize("kind", ["documents", "chunks", "assets"])
async def test_unknown_ids_return_404_with_error_contract(client, seeded, admin, kind):
    r = await client.get(f"/api/v1/{kind}/{MISSING}", headers=admin)
    assert r.status_code == 404
    assert "not found" in r.json()["detail"]


async def test_malformed_id_is_a_validation_error(client, seeded, admin):
    r = await client.get("/api/v1/chunks/not-a-uuid", headers=admin)
    assert r.status_code == 422


# --- documents --------------------------------------------------------------


async def test_list_and_get_documents(client, seeded, admin):
    r = await client.get("/api/v1/documents", headers=admin)
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == 1 and page["limit"] == 50
    doc = page["items"][0]
    assert doc["title"] == "Fixturasana (Fixture Pose)"
    assert (doc["chunk_count"], doc["asset_count"]) == (3, 1)

    r = await client.get(f"/api/v1/documents/{seeded['document_id']}", headers=admin)
    assert r.json()["file_path"] == "1_Ayakta/046_Fixture_Pose.pdf"

    r = await client.get("/api/v1/documents", params={"posture_group": "seated"}, headers=admin)
    assert r.json()["total"] == 0


# --- chunks -----------------------------------------------------------------


async def test_list_chunks_with_filters_and_pagination(client, seeded, admin):
    r = await client.get("/api/v1/chunks", params={"asana": "FIXTURASANA"}, headers=admin)
    assert r.json()["total"] == 3

    r = await client.get("/api/v1/chunks", params={"safety_critical": True}, headers=admin)
    assert [c["section"] for c in r.json()["items"]] == ["Cautions"]

    r = await client.get("/api/v1/chunks", params={"level": 0}, headers=admin)
    assert [c["section_path"] for c in r.json()["items"]] == [["Fixturasana"]]

    r = await client.get("/api/v1/chunks", params={"limit": 1, "offset": 1}, headers=admin)
    body = r.json()
    assert (len(body["items"]), body["total"], body["offset"]) == (1, 3, 1)

    r = await client.get("/api/v1/chunks", params={"limit": 0}, headers=admin)
    assert r.status_code == 422


async def test_get_chunk_includes_parent_and_figures(client, seeded, admin):
    working = next(d for d in seeded["drafts"] if d.section == "Working")
    r = await client.get(f"/api/v1/chunks/{working.chunk_id}", headers=admin)
    assert r.status_code == 200
    body = r.json()
    assert body["content"] == "Body text that must survive parsing."
    assert body["parent"]["section_path"] == ["Fixturasana"]
    (fig,) = body["figures"]
    assert fig["labels"] == ["Psoas major", "Tibialis anterior", "Soleus"]
    assert fig["file_url"] == f"/api/v1/assets/{fig['asset_id']}/file"
    assert "metadata" in body


# --- assets -----------------------------------------------------------------


async def test_asset_metadata_and_file(client, seeded, admin):
    working = next(d for d in seeded["drafts"] if d.section == "Working")
    fig = (await client.get(f"/api/v1/chunks/{working.chunk_id}", headers=admin)).json()["figures"][0]

    r = await client.get(f"/api/v1/assets/{fig['asset_id']}", headers=admin)
    assert r.status_code == 200
    assert len(r.json()["chunk_ids"]) == 3

    r = await client.get(fig["file_url"], headers=admin)
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_resolve_file_refuses_paths_outside_storage(tmp_path):
    from src.database.models import Asset
    from src.shared.errors import NotFoundError

    (tmp_path / "secret.txt").write_text("x")
    storage = tmp_path / "storage"
    storage.mkdir()
    evil = Asset(asset_id=uuid.uuid4(), storage_path="../secret.txt")
    with pytest.raises(NotFoundError):
        resolve_file(evil.asset_id, evil.storage_path, storage)


async def test_missing_file_on_disk_is_404(client, seeded, admin, tmp_path):
    settings = get_settings()
    working = next(d for d in seeded["drafts"] if d.section == "Working")
    fig = (await client.get(f"/api/v1/chunks/{working.chunk_id}", headers=admin)).json()["figures"][0]
    old, settings.storage_dir = settings.storage_dir, tmp_path  # empty directory
    try:
        r = await client.get(fig["file_url"], headers=admin)
    finally:
        settings.storage_dir = old
    assert r.status_code == 404


# --- search -----------------------------------------------------------------


async def test_search_finds_and_ranks_with_headline(client, seeded, admin):
    r = await client.post("/api/v1/search", json={"query": "vertigo wall"}, headers=admin)
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "lexical"
    top = body["hits"][0]
    assert top["chunk"]["section"] == "Cautions"
    assert "**vertigo**" in top["headline"]
    assert top["parent"]["section_path"] == ["Fixturasana"]
    assert len(top["asset_ids"]) == 1


async def test_search_filters_and_no_match(client, seeded, admin):
    r = await client.post(
        "/api/v1/search",
        json={"query": "parsing", "filters": {"safety_critical": True}},
        headers=admin,
    )
    assert r.json()["hits"] == []  # "parsing" only appears in a non-safety chunk

    r = await client.post("/api/v1/search", json={"query": "the and of"}, headers=admin)
    assert r.status_code == 200 and r.json()["hits"] == []  # stop words only: empty tsquery


@pytest.mark.parametrize(
    "payload",
    [{"query": ""}, {"query": "x", "mode": "bm25"}, {"query": "x", "top_k": 0}, {"query": "x" * 501}],  # not a mode
)
async def test_search_rejects_invalid_requests(client, seeded, admin, payload):
    r = await client.post("/api/v1/search", json=payload, headers=admin)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)
