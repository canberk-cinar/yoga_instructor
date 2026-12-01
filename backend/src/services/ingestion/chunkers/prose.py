"""Chunker for running text: the book introduction (0_Giris) and the chapter
introductions (<group>/00_Bolum_Girisi.pdf).

Heading levels, measured in the PDFs:
    chapter title         ClearfaceGothic Medium 20 pt   ("Dynamics of breathing")
    level 1               Syntax-Black 14 pt             ("Breathing Defined")
    level 2               Syntax-Bold 13 pt (blue)       ("Prana and Apana")
    level 3               Syntax-Bold 12 pt, or ClearfaceGothic Medium 12 pt in sidebars
Chapter numbers (36 pt) and drop caps (32 pt single letter: "T" + "he most ...")
are layout, not headings.

Sidebars (ClearfaceGothic text in chapter intros, e.g. the list of sitting
poses) are chunked as a separate stream so they don't interleave with the
main column when lines are read top to bottom.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.services.ingestion.chunkers.common import (
    ChunkDraft,
    PlacedLine,
    attach_footnotes,
    finalize,
    is_footnote,
    is_noise,
    lines_to_paragraphs,
    split_text,
)
from src.services.ingestion.pipeline import BodyLine, ParsedDocument

HEADING_MERGE_GAP = 20.0  # a heading wrapped over several lines


def _heading_level(ln: BodyLine) -> int | None:
    if ln.size >= 30:
        return None  # chapter number / drop cap
    if ln.size >= 19:
        return 0  # chapter title
    if "Black" in ln.font and ln.size >= 13.5:
        return 1
    if ln.role == "heading" or (ln.bold and ln.size >= 12.5):
        return 2
    if (ln.bold and 11.5 <= ln.size < 12.5) or (
        ln.font.startswith("ClearfaceGothicLH-Medium") and 11.5 <= ln.size < 13
    ):
        return 3
    return None


def _is_sidebar(ln: BodyLine) -> bool:
    return ln.font.startswith("ClearfaceGothicLH") and 10.5 <= ln.size < 13


@dataclass(slots=True)
class _Block:
    path: list[str]
    lines: list[PlacedLine] = field(default_factory=list)


def _blocks(lines: list[PlacedLine], chapter: list[str]) -> list[_Block]:
    """Split a stream of lines into blocks at headings, tracking the heading path."""
    path: list[str | None] = [None, None, None]  # level 1..3
    blocks: list[_Block] = []
    prev_heading: tuple[int, PlacedLine] | None = None
    drop_cap = ""
    for pl in lines:
        ln = pl.line
        if ln.size >= 30 and len(ln.text.strip()) == 1:
            drop_cap = ln.text.strip()  # glued to the next body line
            continue
        level = _heading_level(ln)
        if level == 0:
            chapter[:] = [ln.text.strip()]
            path[:] = [None, None, None]  # a new chapter starts a new heading tree
            prev_heading = None
            continue
        if level is not None:
            text = ln.text.strip()
            same_heading = (
                prev_heading is not None
                and prev_heading[0] == level
                and prev_heading[1].page_index == pl.page_index
                and 0 < ln.bbox.top - prev_heading[1].line.bbox.top <= HEADING_MERGE_GAP
            )
            if same_heading:
                path[level - 1] = f"{path[level - 1]} {text}"
            else:
                path[level - 1] = text
                for deeper in range(level, 3):
                    path[deeper] = None
            prev_heading = (level, pl)
            blocks.append(_Block([*chapter, *(p for p in path if p)]))
            continue
        prev_heading = None
        if drop_cap:
            pl = PlacedLine(ln.model_copy(update={"text": drop_cap + ln.text}), pl.page_index, pl.book_page)
            drop_cap = ""
        if not blocks or (blocks[-1].lines and blocks[-1].path != [*chapter, *(p for p in path if p)]):
            blocks.append(_Block([*chapter, *(p for p in path if p)]))
        blocks[-1].lines.append(pl)
    # a heading immediately followed by another heading leaves an empty block
    merged: list[_Block] = []
    for b in blocks:
        if merged and not merged[-1].lines:
            merged[-1] = b
        else:
            merged.append(b)
    return [b for b in merged if b.lines]


def chunk_prose(doc: ParsedDocument, source_id: str) -> list[ChunkDraft]:
    main, sidebar, footnotes = [], [], []
    for page in doc.pages:
        for line in page.lines:
            if is_noise(line):
                continue
            pl = PlacedLine(line, page.index, page.book_page)
            if is_footnote(line):
                footnotes.append(pl)
            elif _is_sidebar(line):
                sidebar.append(pl)
            else:
                main.append(pl)

    chapter: list[str] = []
    blocks = _blocks(main, chapter)
    blocks += [_Block([*b.path[:1], "Sidebar", *b.path[1:]], b.lines) for b in _blocks(sidebar, list(chapter))]

    drafts: list[ChunkDraft] = []
    for block in blocks:
        paragraphs = lines_to_paragraphs(block.lines)
        parts = split_text(paragraphs)
        for n, part in enumerate(parts, start=1):
            path = block.path + ([f"part {n}"] if len(parts) > 1 else [])
            drafts.append(
                ChunkDraft(
                    level=1,
                    section=block.path[-1] if block.path else None,
                    section_path=path,
                    content=part,
                    content_for_embedding=f"{' > '.join(block.path)}: {part}",
                    page_start=block.lines[0].book_page,
                    page_end=block.lines[-1].book_page,
                    start=block.lines[0].position,
                    end=block.lines[-1].position,
                    metadata={"part": n, "parts": len(parts)} if len(parts) > 1 else {},
                )
            )
    attach_footnotes(drafts, footnotes)
    return finalize(drafts, source_id, doc.rel_path)


def link_prose_figures(doc: ParsedDocument, drafts: list[ChunkDraft]) -> list[tuple[int, list[int]]]:
    """A figure illustrates the chunk(s) whose text span contains its position,
    or else the last chunk that starts before it."""
    links = []
    for fi, fig in enumerate(doc.figures):
        pos = (fig.page_index, fig.bbox.top)
        inside = [i for i, d in enumerate(drafts) if d.start.key() <= pos <= d.end.key()]
        if not inside:
            before = [i for i, d in enumerate(drafts) if d.start.key() <= pos]
            inside = before[-1:] or [0]
        links.append((fi, inside))
    return links
