"""Phase 1 pipeline: PDF -> layout -> figures (+ rendered PNGs) -> clean body lines.

Pure with respect to the database: the output is a ParsedDocument that Phase 2
turns into chunks and DB rows.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pypdfium2 as pdfium
from pydantic import BaseModel

from src.ingestion.figures import Figure, detect_figures
from src.ingestion.layout import PageLayout, TextRole, read_pdf
from src.ingestion.manifest import SourceFile
from src.ingestion.render import render_region, save_png

PIPELINE_VERSION = "p1-2026.11.30"
PARSER = "pdfplumber+pypdfium2"


class Box(BaseModel):
    x0: float
    top: float
    x1: float
    bottom: float


class BodyLine(BaseModel):
    text: str
    bbox: Box
    font: str
    size: float
    bold: bool
    italic: bool
    role: str  # body | heading | small_dark (footnotes, sidebars)


class ParsedPage(BaseModel):
    index: int
    book_page: int | None
    lines: list[BodyLine]


class ParsedFigure(BaseModel):
    page_index: int
    book_page: int | None
    kind: str
    bbox: Box
    image_count: int
    labels: list[str]
    caption: str | None
    asset_path: str  # relative to the asset root
    sha256: str
    width: int
    height: int
    dpi: int


class ParsedDocument(BaseModel):
    rel_path: str
    kind: str
    posture_group: str | None
    content_sha256: str
    pipeline_version: str = PIPELINE_VERSION
    parser: str = PARSER
    page_count: int
    pages: list[ParsedPage]
    figures: list[ParsedFigure]
    warnings: list[str]


def _box(b) -> Box:
    return Box(**b.to_dict())


def _book_page(page: PageLayout, source: SourceFile, warnings: list[str]) -> int | None:
    """Prefer the printed page number; fall back to the file name hint."""
    hinted = source.book_page_hint + page.index if source.book_page_hint is not None else None
    if page.book_page is not None and hinted is not None and page.book_page != hinted:
        warnings.append(
            f"page {page.index}: printed number {page.book_page} != file name hint {hinted}"
        )
    return page.book_page if page.book_page is not None else hinted


def _fill_missing_book_pages(pages: list[ParsedPage], warnings: list[str]) -> None:
    """Pages are consecutive, so a missing number follows from the nearest known one.

    Needed for the book introduction: its single-digit page numbers (1-16) use a
    broken glyph encoding and extract as "\x18"; from page 17 on they are readable.
    """
    known = [(p.index, p.book_page) for p in pages if p.book_page is not None]
    if not known:
        return
    filled = 0
    for page in pages:
        if page.book_page is None:
            idx, num = min(known, key=lambda k: abs(k[0] - page.index))
            page.book_page = num + (page.index - idx)
            filled += 1
    if filled:
        warnings.append(f"{filled} page number(s) inferred from neighbouring pages")


def parse_document(source: SourceFile, asset_root: Path, dpi: int) -> ParsedDocument:
    pdf_bytes = source.path.read_bytes()
    layouts = read_pdf(source.path)
    warnings: list[str] = []
    pages: list[ParsedPage] = []
    figures: list[ParsedFigure] = []

    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        for layout in layouts:
            book_page = _book_page(layout, source, warnings)
            page_figures: list[Figure] = detect_figures(layout)
            consumed: set[int] = set()
            for fig in page_figures:
                consumed.update(fig.label_line_ids, fig.caption_line_ids)
                # Any text that overlaps this crop but does not belong to *this* figure
                # (body text, another figure's caption) is masked out.
                own = {*fig.label_line_ids, *fig.caption_line_ids}
                mask = [
                    ln.bbox
                    for ln in layout.lines
                    if ln.id not in own and ln.bbox.intersects(fig.bbox.pad(4.0))
                ]
                image = render_region(pdf, layout.index, fig.bbox, dpi, mask=mask)
                rel = save_png(asset_root, image)
                figures.append(
                    ParsedFigure(
                        page_index=layout.index,
                        book_page=book_page,
                        kind=fig.kind,
                        bbox=_box(fig.bbox),
                        image_count=len(fig.image_bboxes),
                        labels=fig.labels,
                        caption=fig.caption,
                        asset_path=rel.as_posix(),
                        sha256=image.sha256,
                        width=image.width,
                        height=image.height,
                        dpi=dpi,
                    )
                )

            # Body text = everything that is not page furniture and not a figure label/caption.
            # Unclaimed teal captions are kept as body text so no text is lost silently.
            body = [
                BodyLine(
                    text=ln.text,
                    bbox=_box(ln.bbox),
                    font=ln.fontname,
                    size=ln.size,
                    bold=ln.bold,
                    italic=ln.italic,
                    role=ln.role.value,
                )
                for ln in sorted(layout.lines, key=lambda ln: (ln.bbox.top, ln.bbox.x0))
                if ln.id not in consumed and ln.role is not TextRole.furniture
            ]
            orphan_captions = [ln for ln in body if ln.role == TextRole.caption.value]
            if orphan_captions:
                warnings.append(
                    f"page {layout.index}: {len(orphan_captions)} caption line(s) not attached to a figure"
                )
            pages.append(ParsedPage(index=layout.index, book_page=book_page, lines=body))
    finally:
        pdf.close()

    _fill_missing_book_pages(pages, warnings)
    return ParsedDocument(
        rel_path=source.rel_path,
        kind=source.kind,
        posture_group=source.posture_group.value if source.posture_group else None,
        content_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
        page_count=len(layouts),
        pages=pages,
        figures=figures,
        warnings=warnings,
    )
