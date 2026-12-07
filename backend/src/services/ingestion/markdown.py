"""Markdown sources with YAML front matter -> ChunkDrafts (pure, no database).

Used for text that is already clean (the NCCIH "Yoga for Health" chapters), where the
PDF layout pipeline has nothing to do. The structure is the chunking rule:

    front matter     chapter, title, pages, collection, language, optional flags
    # Title          one chunk for the text before the first "##", if there is any
    ## Section       one chunk per section; split only above the token budget

A section path is [book, chapter title, section], so gold labels survive re-ingestion.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from src.services.ingestion.chunkers.common import (
    MAX_TOKENS,
    ChunkDraft,
    Position,
    estimate_tokens,
    finalize,
    split_text,
)

PIPELINE_VERSION = "md-v1"
PARSER = "markdown"
_REQUIRED = ("chapter", "title", "pages", "collection", "language")
_OPTIONAL_METADATA = ("topics", "population", "conditions")


@dataclass(slots=True, frozen=True)
class MarkdownDocument:
    rel_path: str
    title: str
    collection: str
    language: str
    page_start: int
    page_end: int
    content_sha256: str
    meta: dict[str, Any]
    body: str


def discover_markdown(target: Path, data_dir: Path) -> list[tuple[Path, str]]:
    """(path, path relative to the data directory) for one file or every *.md in a directory."""
    target = target.resolve()
    paths = [target] if target.is_file() else sorted(target.glob("*.md"))
    root = data_dir.resolve()
    return [(p, p.relative_to(root).as_posix() if p.is_relative_to(root) else p.name) for p in paths]


def parse_markdown(path: Path, rel_path: str) -> MarkdownDocument:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    parts = text.split("\n---", 1)
    if not text.startswith("---") or len(parts) != 2:
        raise ValueError(f"{rel_path}: front matter block ('---' ... '---') is missing")
    meta = yaml.safe_load(parts[0].removeprefix("---"))
    if not isinstance(meta, dict):
        raise ValueError(f"{rel_path}: front matter is not a mapping")
    missing = [k for k in _REQUIRED if meta.get(k) in (None, "")]
    if missing:
        raise ValueError(f"{rel_path}: front matter lacks {', '.join(missing)}")
    pages = meta["pages"]
    if not (isinstance(pages, list) and len(pages) == 2 and all(isinstance(n, int) for n in pages)):
        raise ValueError(f"{rel_path}: 'pages' must be [first, last]")
    return MarkdownDocument(
        rel_path=rel_path,
        title=str(meta["title"]),
        collection=str(meta["collection"]),
        language=str(meta["language"]),
        page_start=pages[0],
        page_end=pages[1],
        content_sha256=hashlib.sha256(raw).hexdigest(),
        meta=meta,
        body=parts[1],
    )


def _sections(body: str) -> list[tuple[str | None, list[str]]]:
    """(heading, paragraphs) in reading order; heading None = text before the first '##'."""
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    block: list[str] = []

    def close_block() -> None:
        if block:
            sections[-1][1].append("\n".join(block))
            block.clear()

    for line in body.splitlines():
        line = line.rstrip()
        if line.startswith("## "):
            close_block()
            sections.append((line.removeprefix("## ").strip(), []))
        elif line.startswith("# "):
            continue  # the chapter title, already in the front matter
        elif not line:
            close_block()
        else:
            block.append(line)
    close_block()
    return [(heading, paragraphs) for heading, paragraphs in sections if paragraphs]


def chunk_markdown(doc: MarkdownDocument, source_id: str, book_title: str) -> list[ChunkDraft]:
    metadata: dict[str, Any] = {"chapter": doc.meta["chapter"]}
    metadata |= {k: doc.meta[k] for k in _OPTIONAL_METADATA if k in doc.meta}
    drafts: list[ChunkDraft] = []
    for heading, paragraphs in _sections(doc.body):
        base = [book_title, doc.title] + ([heading] if heading else [])
        full = "\n\n".join(paragraphs)
        parts = [full] if estimate_tokens(full) <= MAX_TOKENS else split_text(paragraphs)
        for n, part in enumerate(parts, start=1):
            drafts.append(
                ChunkDraft(
                    level=1,
                    section=heading or doc.title,
                    section_path=base + ([f"part {n}"] if len(parts) > 1 else []),
                    content=part,
                    content_for_embedding=f"{' > '.join(base)}: {part}",
                    page_start=doc.page_start,
                    page_end=doc.page_end,
                    start=Position(0, 0.0),  # no figures to place
                    end=Position(0, 0.0),
                    safety_critical=bool(doc.meta.get("safety_critical", False)),
                    metadata=metadata | ({"part": n, "parts": len(parts)} if len(parts) > 1 else {}),
                )
            )
    if not drafts:
        raise ValueError(f"{doc.rel_path}: no text found below the front matter")
    return finalize(drafts, source_id, doc.rel_path)
