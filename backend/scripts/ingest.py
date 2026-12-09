"""Ingestion command line.

Phase 1:
    python -m scripts.ingest parse data/1_Ayakta/046_Vrksasana_Tree_Pose.pdf
    python -m scripts.ingest parse data/ --out out/parse

`parse` never touches the database. It writes, under --out:
    <rel_path>.json     one ParsedDocument per PDF
    assets/ab/<sha>.png rendered figure crops (content-addressed)
    report.json         per-file and total statistics

Phase 2:
    python -m scripts.ingest seed-source --source-id yoga-anatomy --title "..." \
        --collection anatomy --license LicenseRef-Unreviewed --attribution "..."
    python -m scripts.ingest ingest data/ --source-id yoga-anatomy --dry-run
    python -m scripts.ingest ingest data/ --source-id yoga-anatomy

Markdown sources (clean text with YAML front matter, e.g. data/health):
    python -m scripts.ingest ingest-markdown data/health --source-id nccih-yoga-for-health \\
        --book-title "Yoga for Health" --dry-run

`ingest` parses, chunks and writes documents, chunks, figures and links to the
database (PNGs go to settings.storage_dir). With --dry-run nothing is written to
the database or storage; chunks are dumped as JSON under --out for inspection.
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import json
import resource
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from src.config import BACKEND_DIR, get_settings
from src.database.models import Collection
from src.services.ingestion.manifest import discover
from src.services.ingestion.markdown import chunk_markdown, discover_markdown, parse_markdown
from src.services.ingestion.pipeline import parse_document
from src.shared.coaches import COACHES


def _peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux reports KiB


def cmd_parse(args: argparse.Namespace) -> int:
    settings = get_settings()
    out_dir: Path = args.out.resolve()
    sources = discover(args.target, settings.data_dir)
    if not sources:
        print(f"No PDFs found under {args.target}", file=sys.stderr)
        return 1

    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    started = time.perf_counter()
    for src in sources:
        t0 = time.perf_counter()
        try:
            doc = parse_document(src, asset_root=out_dir, dpi=args.dpi)
        except Exception as exc:  # keep going; one broken file must not hide the others
            failures.append({"file": src.rel_path, "error": repr(exc)})
            print(f"FAIL {src.rel_path}: {exc!r}", file=sys.stderr)
            continue
        target = out_dir / f"{src.rel_path.removesuffix('.pdf')}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc.model_dump_json(indent=2), encoding="utf-8")

        row = {
            "file": src.rel_path,
            "pages": doc.page_count,
            "figures": len(doc.figures),
            "labels": sum(len(f.labels) for f in doc.figures),
            "captions": sum(1 for f in doc.figures if f.caption),
            "figures_without_labels": sum(1 for f in doc.figures if not f.labels),
            "body_lines": sum(len(p.lines) for p in doc.pages),
            "warnings": doc.warnings,
            "seconds": round(time.perf_counter() - t0, 2),
        }
        rows.append(row)
        print(
            f"{row['file']:<75} pages={row['pages']:<3} figures={row['figures']:<3} "
            f"labels={row['labels']:<4} {row['seconds']}s"
        )

    report = {
        "files": len(sources),
        "ok": len(rows),
        "failed": failures,
        "totals": {
            k: sum(r[k] for r in rows)
            for k in ("pages", "figures", "labels", "captions", "figures_without_labels", "body_lines")
        },
        "warnings": sum(len(r["warnings"]) for r in rows),
        "seconds": round(time.perf_counter() - started, 1),
        "peak_rss_mb": round(_peak_rss_mb(), 1),
        "dpi": args.dpi,
        "rows": rows,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    return 1 if failures else 0


def _token_bucket(n: int) -> str:
    for limit, label in ((50, "<50"), (150, "50-149"), (300, "150-299"), (501, "300-500")):
        if n < limit:
            return label
    return ">500"


def _draft_json(d) -> dict:
    return {
        "chunk_id": str(d.chunk_id),
        "parent_chunk_id": str(d.parent_chunk_id) if d.parent_chunk_id else None,
        "level": d.level,
        "section_path": d.section_path,
        "pages": [d.page_start, d.page_end],
        "safety_critical": d.safety_critical,
        "tokens": d.token_count,
        "content": d.content,
        "content_for_embedding": d.content_for_embedding,
    }


async def _ingest(args: argparse.Namespace) -> int:
    from src.database.db import SessionLocal, dispose_engine
    from src.database.db_services.ingestion import count_rows, get_source, write_document
    from src.services.ingestion.chunkers import chunk_document

    settings = get_settings()
    sources = discover(args.target, settings.data_dir)
    if not sources:
        print(f"No PDFs found under {args.target}", file=sys.stderr)
        return 1

    sessionmaker = SessionLocal if not args.dry_run else None
    tmp = tempfile.TemporaryDirectory() if args.dry_run else None
    asset_root = Path(tmp.name) if tmp else settings.storage_dir
    out_dir: Path = args.out.resolve()

    stats: collections.Counter[str] = collections.Counter()
    sections: collections.Counter[str] = collections.Counter()
    buckets: collections.Counter[str] = collections.Counter()
    failures, unlinked = [], []
    started = time.perf_counter()
    try:
        if sessionmaker:
            async with sessionmaker() as session:
                source = await get_source(session, args.source_id)
        for src in sources:
            try:
                doc = parse_document(src, asset_root=asset_root, dpi=args.dpi)
                drafts, links = chunk_document(doc, args.source_id)
            except Exception as exc:
                failures.append({"file": src.rel_path, "error": repr(exc)})
                print(f"FAIL {src.rel_path}: {exc!r}", file=sys.stderr)
                continue

            for d in drafts:
                sections[(d.section or "?") if d.level == 1 else "<header>"] += 1
                buckets[_token_bucket(d.token_count)] += 1
            stats["files"] += 1
            stats["chunks"] += len(drafts)
            stats["safety_critical"] += sum(d.safety_critical for d in drafts)
            stats["figures"] += len(doc.figures)
            unlinked += [f"{src.rel_path} figure {fi}" for fi, members in links if not members]

            if args.dry_run:
                target = out_dir / f"{src.rel_path.removesuffix('.pdf')}.chunks.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps([_draft_json(d) for d in drafts], indent=2), encoding="utf-8")
                line = f"{src.rel_path:<75} chunks={len(drafts):<3} figures={len(doc.figures)}"
            else:
                assert sessionmaker is not None
                async with sessionmaker() as session:  # write_document commits per document
                    result = await write_document(session, source, src, doc, drafts, links)
                stats["links"] += result.links
                stats["deactivated_chunks"] += result.deactivated_chunks
                stats["superseded_documents"] += result.superseded_documents
                line = f"{src.rel_path:<75} chunks={result.chunks:<3} assets={result.assets:<3} links={result.links}"
            print(line)

        report = {
            "mode": "dry-run" if args.dry_run else "write",
            "source_id": args.source_id,
            **stats,
            "failed": failures,
            "unlinked_figures": unlinked,
            "token_buckets": dict(sorted(buckets.items())),
            "sections": dict(sections.most_common()),
            "seconds": round(time.perf_counter() - started, 1),
            "peak_rss_mb": round(_peak_rss_mb(), 1),
        }
        if sessionmaker:
            async with sessionmaker() as session:
                report["db_totals"] = await count_rows(session)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "ingest_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "sections"}, indent=2))
        return 1 if failures else 0
    finally:
        if sessionmaker:
            await dispose_engine()
        if tmp:
            tmp.cleanup()


def cmd_ingest(args: argparse.Namespace) -> int:
    return asyncio.run(_ingest(args))


async def _ingest_markdown(args: argparse.Namespace) -> int:
    from src.database.db import SessionLocal, dispose_engine
    from src.database.db_services.ingestion import count_rows, get_source, write_markdown_document

    files = discover_markdown(args.target, get_settings().data_dir)
    if not files:
        print(f"No Markdown files found under {args.target}", file=sys.stderr)
        return 1

    # Parse and chunk everything first: a broken file stops the run before any write.
    chunked = []
    for path, rel_path in files:
        doc = parse_markdown(path, rel_path)
        chunked.append((doc, chunk_markdown(doc, args.source_id, args.book_title)))

    all_drafts = [d for _, drafts in chunked for d in drafts]
    report: dict[str, Any] = {
        "mode": "dry-run" if args.dry_run else "write",
        "source_id": args.source_id,
        "files": len(chunked),
        "chunks": len(all_drafts),
        "safety_critical": sum(d.safety_critical for d in all_drafts),
        "token_buckets": dict(sorted(collections.Counter(_token_bucket(d.token_count) for d in all_drafts).items())),
    }
    out_dir: Path = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.dry_run:
        dump = {doc.rel_path: [_draft_json(d) for d in drafts] for doc, drafts in chunked}
        (out_dir / "markdown_chunks.json").write_text(json.dumps(dump, indent=2), encoding="utf-8")
    else:
        try:
            async with SessionLocal() as session:
                source = await get_source(session, args.source_id)
            wrong = [doc.rel_path for doc, _ in chunked if doc.collection != source.collection.value]
            if wrong:
                print(f"Collection differs from source {args.source_id!r}: {wrong}", file=sys.stderr)
                return 1
            for doc, drafts in chunked:
                async with SessionLocal() as session:  # one commit per file
                    result = await write_markdown_document(session, source, doc, drafts)
                print(f"{doc.rel_path:<75} chunks={result.chunks:<3} deactivated={result.deactivated_chunks}")
            async with SessionLocal() as session:
                report["db_totals"] = await count_rows(session)
        finally:
            await dispose_engine()
    print(json.dumps(report, indent=2))
    return 0


def cmd_ingest_markdown(args: argparse.Namespace) -> int:
    return asyncio.run(_ingest_markdown(args))


async def _seed_source(args: argparse.Namespace) -> int:
    from src.database.db import SessionLocal, dispose_engine
    from src.database.db_services.ingestion import upsert_source

    try:
        async with SessionLocal() as session:
            await upsert_source(
                session,
                source_id=args.source_id,
                title=args.title,
                collection=Collection(args.collection),
                license_spdx=args.license,
                attribution=args.attribution,
                publisher=args.publisher,
                authors=args.author or [],
                is_approved=args.approved,
                domain=args.domain,
            )
    finally:
        await dispose_engine()
    print(f"source {args.source_id!r} saved (domain={args.domain}, approved={args.approved})")
    return 0


def cmd_seed_source(args: argparse.Namespace) -> int:
    return asyncio.run(_seed_source(args))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m scripts.ingest")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("parse", help="Parse PDFs and render figures (no database writes)")
    p.add_argument("target", type=Path, help="A PDF file or a directory of PDFs")
    p.add_argument("--out", type=Path, default=BACKEND_DIR / "out" / "parse")
    p.add_argument("--dpi", type=int, default=get_settings().figure_dpi)
    p.set_defaults(func=cmd_parse)

    s = sub.add_parser("seed-source", help="Create or update a row in `sources`")
    s.add_argument("--source-id", required=True)
    s.add_argument("--title", required=True)
    s.add_argument("--collection", required=True, choices=[c.value for c in Collection])
    s.add_argument("--license", required=True, help="SPDX id, or LicenseRef-... if unknown")
    s.add_argument("--attribution", required=True)
    s.add_argument("--publisher")
    s.add_argument("--author", action="append", help="repeat for several authors")
    s.add_argument(
        "--domain",
        default="yoga",
        choices=sorted({c.domain for c in COACHES.values()}),
        help="which coach may cite this source (shared/coaches.py)",
    )
    s.add_argument("--approved", action="store_true", help="license reviewed; allowed for retrieval")
    s.set_defaults(func=cmd_seed_source)

    i = sub.add_parser("ingest", help="Parse, chunk and write PDFs to the database")
    i.add_argument("target", type=Path, help="A PDF file or a directory of PDFs")
    i.add_argument("--source-id", required=True)
    i.add_argument("--dry-run", action="store_true", help="no database or storage writes")
    i.add_argument("--out", type=Path, default=BACKEND_DIR / "out" / "ingest")
    i.add_argument("--dpi", type=int, default=get_settings().figure_dpi)
    i.set_defaults(func=cmd_ingest)

    m = sub.add_parser("ingest-markdown", help="Chunk Markdown files with front matter and write them")
    m.add_argument("target", type=Path, help="A .md file or a directory of them")
    m.add_argument("--source-id", required=True)
    m.add_argument("--book-title", required=True, help="First element of every section path")
    m.add_argument("--dry-run", action="store_true", help="no database writes")
    m.add_argument("--out", type=Path, default=BACKEND_DIR / "out" / "ingest")
    m.set_defaults(func=cmd_ingest_markdown)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
