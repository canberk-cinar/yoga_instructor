"""Ingestion command line.

Phase 1:
    python -m src.ingestion.cli parse data/1_Ayakta/046_Vrksasana_Tree_Pose.pdf
    python -m src.ingestion.cli parse data/ --out out/parse

`parse` never touches the database. It writes, under --out:
    <rel_path>.json     one ParsedDocument per PDF
    assets/ab/<sha>.png rendered figure crops (content-addressed)
    report.json         per-file and total statistics
"""

from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path

from src.config import BACKEND_DIR, get_settings
from src.ingestion.manifest import discover
from src.ingestion.pipeline import parse_document


def _peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux reports KiB


def cmd_parse(args: argparse.Namespace) -> int:
    settings = get_settings()
    out_dir: Path = args.out.resolve()
    sources = discover(args.target, settings.data_dir)
    if not sources:
        print(f"No PDFs found under {args.target}", file=sys.stderr)
        return 1

    rows, failures = [], []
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.ingestion.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("parse", help="Parse PDFs and render figures (no database writes)")
    p.add_argument("target", type=Path, help="A PDF file or a directory of PDFs")
    p.add_argument("--out", type=Path, default=BACKEND_DIR / "out" / "parse")
    p.add_argument("--dpi", type=int, default=get_settings().figure_dpi)
    p.set_defaults(func=cmd_parse)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
