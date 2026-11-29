"""Chunker for pose files (data/<group>/<NNN>_<Pose>.pdf).

Every pose file follows the same template:

    <Sanskrit name>        18 pt         \\
    <English name>         12 pt bold     |  header block -> level-0 chunk
    <pronunciation>        11 pt          |
    <etymology lines>      11 pt italic  /
    Classification and Level   (blue 14 pt heading)  \\
    Joint Actions / Working / Lengthening / ...       |  one level-1 chunk per section
    "<Pose> Variation"  (blue heading)                 -> new level-0 header for the variation
        <variation name> 12 pt bold, optional pronunciation / English name / etymology
        sub-sections as 11 pt bold lines at the left margin
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.ingestion.chunkers.common import (
    MAX_TOKENS,
    ChunkDraft,
    PlacedLine,
    Position,
    attach_footnotes,
    estimate_tokens,
    finalize,
    is_footnote,
    is_noise,
    lines_to_paragraphs,
    split_text,
)
from src.ingestion.pipeline import ParsedDocument

# Sections whose text is about risk (injury, contraindication). Only 3 pose
# files have a "Cautions" heading; most warnings live under "Obstacles".
SAFETY_SECTION_PREFIXES = ("Cautions", "Obstacles")

LEFT_MARGIN_MAX = 63.0  # sub-headings start at x = 60; inline labels at x = 75
RUNNING_HEAD_MAX_TOP = 75.0  # continuation pages repeat the pose name at the top in 10 pt


def _is_pronunciation(text: str) -> bool:
    """'vrik-SHAHS-anna', 'oo-TEE-tah trik-cone-AHS-anna': every word hyphenated."""
    words = text.split()
    return bool(words) and all("-" in w for w in words) and any(c.isupper() for c in text)


def _clean_heading(text: str) -> str:
    return text.strip().rstrip(":").strip()


@dataclass(slots=True)
class _Header:
    sanskrit: str | None = None
    english: str | None = None
    pronunciation: str | None = None
    etymology: list[str] = field(default_factory=list)
    start: Position | None = None
    book_page: int | None = None


@dataclass(slots=True)
class _Section:
    name: str
    lines: list[PlacedLine] = field(default_factory=list)


@dataclass(slots=True)
class _Variant:
    """The main pose or one of its variations."""

    key: str
    header: _Header
    is_variation: bool
    sections: list[_Section] = field(default_factory=list)


def _placed_lines(doc: ParsedDocument) -> tuple[list[PlacedLine], list[PlacedLine]]:
    body, footnotes = [], []
    for page in doc.pages:
        for line in page.lines:
            if is_noise(line):
                continue
            pl = PlacedLine(line, page.index, page.book_page)
            if is_footnote(line):
                footnotes.append(pl)
            elif (
                page.index > 0
                and line.size <= 10.5
                and not line.bold
                and line.bbox.top < RUNNING_HEAD_MAX_TOP
            ):
                continue  # running head on continuation pages ("Vrksasana  (continued)")
            else:
                body.append(pl)
    return body, footnotes


def _is_subheading(pl: PlacedLine) -> bool:
    """11 pt bold line at the left margin without an inline colon, e.g. "Working"
    inside a variation. Inline labels ("Lifted leg: ...") are indented and have a colon."""
    ln = pl.line
    text = ln.text.strip()
    return (
        ln.bold
        and 10.5 <= ln.size <= 11.5
        and ln.bbox.x0 <= LEFT_MARGIN_MAX
        and ":" not in text.rstrip(":")
        and len(text) < 60
    )


def _parse(doc: ParsedDocument) -> tuple[list[_Variant], list[PlacedLine]]:
    lines, footnotes = _placed_lines(doc)
    main = _Variant(key="pose", header=_Header(), is_variation=False)
    variants = [main]
    current = main
    in_header = True  # reading a header block (main or variation)
    i = 0
    while i < len(lines):
        pl = lines[i]
        ln = pl.line
        text = ln.text.strip()
        hdr = current.header

        if ln.role == "heading" and "Variation" in text:
            current = _Variant(
                key=f"variation:{len(variants)}",
                header=_Header(start=pl.position, book_page=pl.book_page),
                is_variation=True,
            )
            variants.append(current)
            in_header = True
            i += 1
            continue

        if in_header:
            if ln.size >= 17 and hdr.english is None:  # Sanskrit title (may wrap)
                hdr.sanskrit = f"{hdr.sanskrit} {text}" if hdr.sanskrit else text
                hdr.start = hdr.start or pl.position
                hdr.book_page = hdr.book_page or pl.book_page
                i += 1
                continue
            if ln.bold and 11.5 <= ln.size <= 12.5 and hdr.pronunciation is None and not hdr.etymology:
                # 12 pt bold: the English name of a pose, or the name of a variation.
                # Consecutive lines are one wrapped name.
                if current.is_variation:
                    hdr.sanskrit = f"{hdr.sanskrit} {text}" if hdr.sanskrit else text
                else:
                    hdr.english = f"{hdr.english} {text}" if hdr.english else text
                i += 1
                continue
            if _is_pronunciation(text) and hdr.pronunciation is None:
                hdr.pronunciation = text
                i += 1
                continue
            if ln.italic and "=" in text:
                hdr.etymology.append(text)
                i += 1
                continue
            if (
                current.is_variation
                and _is_subheading(pl)
                and hdr.english is None
                and not _known_section(text)
            ):
                hdr.english = text  # e.g. "Equal Standing, Prayer Pose"
                i += 1
                continue
            in_header = False  # first line that is not part of the header

        if ln.role == "heading" or _is_subheading(pl) or (
            ln.bold and 11.5 <= ln.size <= 12.5
        ):
            current.sections.append(_Section(_clean_heading(text)))
        else:
            if not current.sections:
                current.sections.append(_Section("Description"))
            current.sections[-1].lines.append(pl)
        i += 1
    return variants, footnotes


_KNOWN = {
    "Classification and Level", "Key Structures", "Joint Actions", "Joint and Limb Actions",
    "Working", "Lengthening", "Notes", "Obstacles", "Obstacles and Notes", "Breathing",
    "Cautions", "Terminology Note",
}


def _known_section(text: str) -> bool:
    return _clean_heading(text) in _KNOWN


def _header_text(v: _Variant, main: _Header) -> str:
    h = v.header
    parts = []
    if v.is_variation:
        parts.append(f"Variation of {main.sanskrit} ({main.english}): {h.sanskrit}")
        if h.english:
            parts.append(f"English name: {h.english}")
    else:
        parts.append(f"{h.sanskrit} ({h.english})")
    if h.pronunciation:
        parts.append(f"Pronunciation: {h.pronunciation}")
    if h.etymology:
        parts.append("Etymology: " + "; ".join(h.etymology))
    return "\n".join(parts)


def chunk_pose(doc: ParsedDocument, source_id: str) -> tuple[list[ChunkDraft], list[_Variant]]:
    variants, footnotes = _parse(doc)
    main = variants[0].header
    if not main.sanskrit:
        raise ValueError(f"{doc.rel_path}: pose title (18 pt) not found")

    drafts: list[ChunkDraft] = []
    for v in variants:
        h = v.header
        var_name = h.sanskrit if v.is_variation else None
        base_path = [main.sanskrit] + ([var_name] if var_name else [])
        start = h.start or Position(0, 0.0)
        header_content = _header_text(v, main)
        sections_list = ", ".join(s.name for s in v.sections)
        drafts.append(
            ChunkDraft(
                level=0,
                section=None,
                section_path=base_path,
                content=header_content,
                content_for_embedding=f"{header_content}\nSections: {sections_list}",
                page_start=h.book_page,
                page_end=h.book_page,
                start=start,
                end=start,
                asana_sanskrit=main.sanskrit,
                asana_en=main.english,
                variation=var_name,
                key=v.key,
                parent_key=None if not v.is_variation else "pose",
                metadata={"kind": "variation_header" if v.is_variation else "pose_header"},
            )
        )
        prefix = f"{main.sanskrit} ({main.english})" + (f" — {var_name}" if var_name else "")
        for sec in v.sections:
            if not sec.lines:
                continue
            paragraphs = lines_to_paragraphs(sec.lines)
            full = "\n\n".join(paragraphs)
            parts = [full] if estimate_tokens(full) <= MAX_TOKENS else split_text(paragraphs)
            for n, part in enumerate(parts, start=1):
                path = [*base_path, sec.name] + ([f"part {n}"] if len(parts) > 1 else [])
                drafts.append(
                    ChunkDraft(
                        level=1,
                        section=sec.name,
                        section_path=path,
                        content=part,
                        content_for_embedding=f"{prefix} — {sec.name}: {part}",
                        page_start=sec.lines[0].book_page,
                        page_end=sec.lines[-1].book_page,
                        start=sec.lines[0].position,
                        end=sec.lines[-1].position,
                        asana_sanskrit=main.sanskrit,
                        asana_en=main.english,
                        variation=var_name,
                        safety_critical=sec.name.startswith(SAFETY_SECTION_PREFIXES),
                        parent_key=v.key,
                        metadata={"part": n, "parts": len(parts)} if len(parts) > 1 else {},
                    )
                )
    attach_footnotes(drafts, footnotes)
    return finalize(drafts, source_id, doc.rel_path), variants


def link_pose_figures(doc: ParsedDocument, drafts: list[ChunkDraft]) -> list[tuple[int, list[int]]]:
    """Each figure illustrates the variant (main pose or a variation) whose
    header comes before it in reading order. Returns (figure index, draft indexes)."""
    headers = sorted(
        ((d.start.key(), d.key) for d in drafts if d.level == 0),
        key=lambda t: t[0],
    )
    links = []
    for fi, fig in enumerate(doc.figures):
        pos = (fig.page_index, fig.bbox.top)
        owner = headers[0][1]
        for start, key in headers:
            if start <= pos:
                owner = key
        # the variant's own header + its content chunks (not the headers of other variants)
        members = [
            i
            for i, d in enumerate(drafts)
            if d.key == owner or (d.parent_key == owner and d.level == 1)
        ]
        links.append((fi, members))
    return links
