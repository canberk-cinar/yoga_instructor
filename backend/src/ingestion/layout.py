"""Turns one pdfplumber page into a small, typed layout model:
text lines (with font/colour), raster images, framed boxes and leader segments.

Everything downstream (figure detection, chunking) works on this model only,
so it can be unit-tested without real PDFs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum

import pdfplumber
from pdfplumber.page import Page

from src.ingestion.geometry import BBox, Point

# Colours observed in this book (RGB, 0..1). Matching uses a tolerance.
TEXT_DARK = (0.153, 0.145, 0.145)  # body text and figure labels
ACCENT_TEAL = (0.314, 0.522, 0.584)  # figure captions and figure frames
HEADING_BLUE = (0.0, 0.357, 0.42)  # section headings ("Working", "Cautions", ...)

SMALL_TEXT_MAX_PT = 9.5  # labels and captions are 9 pt; body text is 10-11 pt
HEADER_ZONE_PT = 48  # running heads live above this line
FOOTER_ZONE_PT = 672  # page numbers live below this line (pages are 720 pt high)


class TextRole(StrEnum):
    body = "body"
    heading = "heading"
    small_dark = "small_dark"  # candidate figure label (or sidebar/footnote text)
    caption = "caption"
    furniture = "furniture"  # running heads, page numbers


@dataclass(slots=True)
class TextLine:
    """A run of words on one baseline that share font size and colour."""

    id: int
    text: str
    bbox: BBox
    fontname: str
    size: float
    color: tuple[float, ...] | None
    role: TextRole = TextRole.body

    @property
    def bold(self) -> bool:
        return any(s in self.fontname for s in ("Bold", "Black"))

    @property
    def italic(self) -> bool:
        return "Italic" in self.fontname


@dataclass(slots=True)
class Segment:
    """A vector stroke (straight line or curve). Leader lines are segments."""

    start: Point
    end: Point
    bbox: BBox


@dataclass(slots=True)
class PageLayout:
    index: int  # 0-based page index inside the PDF file
    width: float
    height: float
    book_page: int | None  # printed page number, if found
    lines: list[TextLine]
    images: list[BBox]
    frames: list[BBox]  # teal- or blue-stroked rectangles (figure boxes)
    segments: list[Segment]
    notes: list[str] = field(default_factory=list)


def _norm_color(c) -> tuple[float, ...] | None:
    if c is None:
        return None
    if isinstance(c, (int, float)):
        return (float(c),)
    return tuple(round(float(v), 3) for v in c)


def color_close(a: tuple[float, ...] | None, b: tuple[float, ...], tol: float = 0.03) -> bool:
    return a is not None and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _classify(line: TextLine, page_height: float) -> TextRole:
    if line.bbox.bottom <= HEADER_ZONE_PT or line.bbox.top >= FOOTER_ZONE_PT * page_height / 720:
        return TextRole.furniture
    if color_close(line.color, HEADING_BLUE):
        return TextRole.heading
    if line.size <= SMALL_TEXT_MAX_PT:
        if color_close(line.color, ACCENT_TEAL):
            return TextRole.caption
        return TextRole.small_dark
    return TextRole.body


def group_words_into_lines(words: list[dict], start_id: int = 0) -> list[TextLine]:
    """Merge pdfplumber words into lines.

    Two words join when they sit on the same baseline (|top| diff <= 1.5 pt),
    share font size and colour, and the horizontal gap is small relative to the
    font size. A large gap means a different label/column on the same height,
    e.g. two muscle labels on opposite sides of a figure.
    """
    words = sorted(words, key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[TextLine] = []
    current: list[dict] = []

    def flush() -> None:
        if not current:
            return
        first = current[0]
        lines.append(
            TextLine(
                id=start_id + len(lines),
                text=" ".join(w["text"] for w in current),
                bbox=BBox(
                    min(w["x0"] for w in current),
                    min(w["top"] for w in current),
                    max(w["x1"] for w in current),
                    max(w["bottom"] for w in current),
                ),
                fontname=first["fontname"].split("+")[-1],
                size=round(first["size"], 1),
                color=_norm_color(first.get("non_stroking_color")),
            )
        )
        current.clear()

    for w in words:
        if current:
            prev = current[-1]
            same_line = abs(w["top"] - prev["top"]) <= 1.5
            same_style = (
                abs(w["size"] - prev["size"]) < 0.2
                and _norm_color(w.get("non_stroking_color"))
                == _norm_color(prev.get("non_stroking_color"))
            )
            gap = w["x0"] - prev["x1"]
            if not (same_line and same_style and -1 <= gap <= 0.9 * w["size"]):
                flush()
        current.append(w)
    flush()
    return lines


_PAGE_NO = re.compile(r"^\d{1,3}$")


def _find_book_page(lines: list[TextLine]) -> int | None:
    for line in lines:
        if line.role is TextRole.furniture:
            for token in line.text.split():
                if _PAGE_NO.match(token):
                    return int(token)
    return None


def read_page(page: Page) -> PageLayout:
    words = page.extract_words(
        extra_attrs=["fontname", "size", "non_stroking_color"],
        keep_blank_chars=False,
        use_text_flow=False,
    )
    lines = group_words_into_lines(words)
    for line in lines:
        line.role = _classify(line, page.height)

    images = [BBox.of(im) for im in page.images]
    # Figure frames are stroked teal on most pages, but heading-blue on some
    # (e.g. Salamba Sarvangasana p.145). Frames without an image are ignored later.
    frames = [
        BBox.of(r)
        for r in page.rects
        if r.get("stroke")
        and any(
            color_close(_norm_color(r.get("stroking_color")), c) for c in (ACCENT_TEAL, HEADING_BLUE)
        )
    ]
    segments = [
        Segment(start=obj["pts"][0], end=obj["pts"][-1], bbox=BBox.of(obj))
        for obj in (*page.lines, *page.curves)
        if obj.get("pts") and len(obj["pts"]) >= 2
    ]
    return PageLayout(
        index=page.page_number - 1,
        width=float(page.width),
        height=float(page.height),
        book_page=_find_book_page(lines),
        lines=lines,
        images=images,
        frames=frames,
        segments=segments,
    )


def read_pdf(path) -> list[PageLayout]:
    with pdfplumber.open(path) as pdf:
        return [read_page(p) for p in pdf.pages]
