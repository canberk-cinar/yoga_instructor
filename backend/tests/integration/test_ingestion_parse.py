"""End-to-end Phase 1 parsing on a generated fixture PDF (no copyrighted data)."""

import json

import pytest
from PIL import Image

from scripts import ingest as cli
from src.services.ingestion.manifest import describe
from src.services.ingestion.pipeline import parse_document
from tests.fixtures.make_pdf import build_fixture_pdf


@pytest.fixture
def fixture_pdf(tmp_path):
    data_dir = tmp_path / "data"
    pdf = data_dir / "1_Ayakta" / "046_Fixture_Pose.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(build_fixture_pdf())
    return data_dir, pdf


def test_parse_document_extracts_figure_labels_and_clean_body(fixture_pdf, tmp_path):
    data_dir, pdf = fixture_pdf
    doc = parse_document(describe(pdf, data_dir), asset_root=tmp_path / "out", dpi=72)

    assert doc.page_count == 1
    assert doc.posture_group == "standing"
    (fig,) = doc.figures
    assert fig.labels == ["Psoas major", "Tibialis anterior", "Soleus"]
    assert fig.caption == "A fixture caption under the drawing."
    assert fig.book_page == 46

    body = [ln.text for ln in doc.pages[0].lines]
    assert "Body text that must survive parsing." in body
    assert "Working" in body
    for gone in ("Psoas major", "Tibialis", "anterior", "Soleus", "YOGA ANATOMY", "46"):
        assert gone not in body, f"{gone!r} leaked into body text"
    heading = next(ln for ln in doc.pages[0].lines if ln.text == "Working")
    assert heading.role == "heading"


def test_rendered_png_is_content_addressed_and_idempotent(fixture_pdf, tmp_path):
    data_dir, pdf = fixture_pdf
    out = tmp_path / "out"
    first = parse_document(describe(pdf, data_dir), asset_root=out, dpi=144)
    second = parse_document(describe(pdf, data_dir), asset_root=out, dpi=144)

    fig = first.figures[0]
    png = out / fig.asset_path
    assert png.exists()
    assert fig.asset_path == f"assets/{fig.sha256[:2]}/{fig.sha256}.png"
    assert second.figures[0].sha256 == fig.sha256  # deterministic rendering
    assert len(list(out.rglob("*.png"))) == 1  # no duplicate files
    with Image.open(png) as im:
        assert (im.width, im.height) == (fig.width, fig.height)
        # 144 dpi = 2x scale: the region is wider than the image (labels on the left)
        assert im.width > 200 * 2


def test_cli_parse_writes_json_and_report(fixture_pdf, tmp_path, monkeypatch):
    data_dir, pdf = fixture_pdf
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "data_dir", data_dir)
    out = tmp_path / "cli_out"
    assert cli.main(["parse", str(pdf), "--out", str(out), "--dpi", "72"]) == 0

    report = json.loads((out / "report.json").read_text())
    assert report["ok"] == 1 and report["failed"] == []
    assert report["totals"]["labels"] == 3
    doc = json.loads((out / "1_Ayakta" / "046_Fixture_Pose.json").read_text())
    assert doc["figures"][0]["labels"][0] == "Psoas major"
