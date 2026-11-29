"""Building blocks shared by the pose and prose chunkers.

A chunker turns a ParsedDocument (Phase 1 output) into ChunkDrafts: plain
data with everything the writer needs, but no database ids except the
deterministic chunk_id.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field

from src.ingestion.pipeline import BodyLine

# Fixed namespace: chunk ids must stay identical across runs and machines.
CHUNK_NAMESPACE = uuid.UUID("6f3c1a52-2d0e-4c1b-9f57-3b8f0a7d9e21")

TARGET_TOKENS = 400  # prose chunks aim for 300-500 estimated tokens
MAX_TOKENS = 500
OVERLAP_TOKENS = 50  # ~10-15 % of a chunk is repeated at the start of the next one

_TOKEN = re.compile(r"\w+|[^\w\s]")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")


def estimate_tokens(text: str) -> int:
    """Cheap token estimate (words + punctuation).

    Subword tokenizers (bge-m3 uses XLM-R's) usually produce somewhat more
    tokens than this; the estimate only steers chunk sizes, it is not a limit
    the embedding model enforces. Phase 5 can switch to the real tokenizer.
    """
    return len(_TOKEN.findall(text))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_chunk_id(source_id: str, rel_path: str, section_path: list[str], content: str) -> uuid.UUID:
    """Deterministic id: same source file + same place + same text -> same id.

    Re-ingesting unchanged content therefore upserts the same rows instead of
    creating duplicates, and ids referenced elsewhere (gold set, caches) survive.
    """
    key = "|".join([source_id, rel_path, " > ".join(section_path), sha256_text(content)])
    return uuid.uuid5(CHUNK_NAMESPACE, key)


@dataclass(slots=True)
class Position:
    """Where a piece of text sits in the document (for figure linking)."""

    page_index: int
    top: float

    def key(self) -> tuple[int, float]:
        return (self.page_index, self.top)


@dataclass(slots=True)
class ChunkDraft:
    level: int  # 0 = pose/variation header, 1 = content
    section: str | None
    section_path: list[str]
    content: str
    content_for_embedding: str
    page_start: int | None
    page_end: int | None
    start: Position
    end: Position
    asana_sanskrit: str | None = None
    asana_en: str | None = None
    variation: str | None = None
    safety_critical: bool = False
    key: str | None = None  # set on header chunks so children can reference them
    parent_key: str | None = None  # resolved to parent_chunk_id in finalize()
    metadata: dict = field(default_factory=dict)
    # Assigned by finalize(), once the content is final (footnotes appended etc.)
    chunk_id: uuid.UUID | None = None
    parent_chunk_id: uuid.UUID | None = None
    ordinal: int = 0

    @property
    def content_sha256(self) -> str:
        return sha256_text(self.content)

    @property
    def token_count(self) -> int:
        return estimate_tokens(self.content)


# --- turning lines into paragraphs ------------------------------------------


@dataclass(slots=True)
class PlacedLine:
    """A body line plus where it came from."""

    line: BodyLine
    page_index: int
    book_page: int | None

    @property
    def text(self) -> str:
        return self.line.text

    @property
    def x0(self) -> float:
        return self.line.bbox.x0

    @property
    def position(self) -> Position:
        return Position(self.page_index, self.line.bbox.top)


def _join(text: str, nxt: str) -> str:
    """Join two lines, removing an end-of-line hyphen when the next line
    continues the word in lower case ("adduc-" + "tor" -> "adductor")."""
    if not text:
        return nxt
    if text.endswith("-") and nxt[:1].islower():
        return text[:-1] + nxt
    return f"{text} {nxt}"


def lines_to_paragraphs(lines: list[PlacedLine]) -> list[str]:
    """Rebuild paragraphs from the indentation pattern used in the book.

    - First-line indent: a line ~12 pt right of the margin starts a paragraph
      (60 -> 72 in pose pages).
    - Hanging indent: list items start at the margin and continue ~15 pt to the
      right (75 -> 90); a line moving back left starts a new item.
    The 13 pt threshold separates the two cases. A break also requires the
    previous line to end a sentence (see below).
    """
    if not lines:
        return []
    margin = min(pl.x0 for pl in lines)
    paragraphs: list[str] = []
    current = ""
    prev_x = None
    for pl in lines:
        x = pl.x0
        # Only break after a line that ends a sentence: text wrapping around a
        # figure also shifts x, but mid-sentence.
        ended = current.rstrip().endswith((".", "!", "?", ":", "”", '"', ")"))
        new_para = prev_x is not None and ended and (
            (x > prev_x + 5 and x - margin <= 13) or x < prev_x - 5
        )
        if new_para and current:
            paragraphs.append(current)
            current = ""
        current = _join(current, pl.text.strip())
        prev_x = x
    if current:
        paragraphs.append(current)
    return paragraphs


def split_text(paragraphs: list[str]) -> list[str]:
    """Pack paragraphs into chunks of ~TARGET_TOKENS (never above MAX_TOKENS
    unless a single sentence is longer), with OVERLAP_TOKENS of the previous
    chunk's tail repeated at the start of the next one.

    Overlap keeps a sentence that depends on its predecessor ("This is why ...")
    retrievable with its context.
    """
    units: list[str] = []
    for para in paragraphs:
        if estimate_tokens(para) <= MAX_TOKENS:
            units.append(para)
        else:
            units.extend(s for s in _SENTENCE_END.split(para) if s.strip())

    chunks: list[str] = []
    current: list[str] = []
    size = 0
    fresh = False  # does `current` hold anything beyond the overlap tail?

    def flush() -> None:
        nonlocal current, size, fresh
        chunks.append("\n\n".join(current))
        tail = _tail(current, OVERLAP_TOKENS)
        current, size = ([tail], estimate_tokens(tail)) if tail else ([], 0)
        fresh = False

    for unit in units:
        n = estimate_tokens(unit)
        if fresh and size + n > MAX_TOKENS:
            flush()
        if not fresh and size + n > MAX_TOKENS:
            current, size = [], 0  # the overlap tail would push this chunk over the limit
        current.append(unit)
        size += n
        fresh = True
        if size >= TARGET_TOKENS:
            flush()
    if fresh:
        chunks.append("\n\n".join(current))
    return chunks


def _tail(units: list[str], budget: int) -> str:
    """Last sentences of the chunk, up to `budget` estimated tokens."""
    sentences = _SENTENCE_END.split(units[-1])
    picked: list[str] = []
    total = 0
    for s in reversed(sentences):
        n = estimate_tokens(s)
        if total + n > budget:
            break
        picked.insert(0, s)
        total += n
    return " ".join(picked)


# --- line filters shared by both chunkers -----------------------------------

FOOTNOTE_MAX_PT = 7.5
MARKER_MAX_PT = 6.0


def is_noise(line: BodyLine) -> bool:
    """Lines that carry no content: footnote markers, stray single glyphs,
    "(continued)" markers."""
    text = line.text.strip()
    if line.size < MARKER_MAX_PT:
        return True  # superscript footnote markers
    if len(text) <= 1 and line.size < 30:
        return True  # ornament glyphs, panel letters left over from figures
    return text == "(continued)"


def is_footnote(line: BodyLine) -> bool:
    return MARKER_MAX_PT <= line.size <= FOOTNOTE_MAX_PT


def attach_footnotes(drafts: list[ChunkDraft], footnotes: list[PlacedLine]) -> None:
    """Append each page's footnote text to the last content chunk that covers
    that page, so the footnote is retrieved together with the text it explains."""
    by_page: dict[int, list[str]] = {}
    for fl in footnotes:
        by_page.setdefault(fl.page_index, []).append(fl.text.strip())
    for page, texts in by_page.items():
        owners = [d for d in drafts if d.level == 1 and d.start.page_index <= page <= d.end.page_index]
        if not owners:
            continue
        target = owners[-1]
        note = _join_lines(texts)
        target.content += f"\n\nFootnote: {note}"
        target.content_for_embedding += f"\n\nFootnote: {note}"


def _join_lines(texts: list[str]) -> str:
    out = ""
    for t in texts:
        out = _join(out, t)
    return out


def finalize(drafts: list[ChunkDraft], source_id: str, rel_path: str) -> list[ChunkDraft]:
    """Assign ordinals and deterministic ids, then resolve parent keys."""
    by_key: dict[str, ChunkDraft] = {}
    seen: set[uuid.UUID] = set()
    for i, d in enumerate(drafts):
        d.ordinal = i
        d.chunk_id = make_chunk_id(source_id, rel_path, d.section_path, d.content)
        if d.chunk_id in seen:  # identical text at the same path: disambiguate by position
            d.chunk_id = make_chunk_id(source_id, rel_path, [*d.section_path, f"#{i}"], d.content)
        seen.add(d.chunk_id)
        if d.key:
            by_key[d.key] = d
    for d in drafts:
        if d.parent_key:
            d.parent_chunk_id = by_key[d.parent_key].chunk_id
    return drafts
