"""Glossary command line.

    python -m src.glossary.cli load            # seeds/glossary.yaml -> glossary tables
    python -m src.glossary.cli match "Tekne pozu hangi seviyede?"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from src.config import get_settings
from src.glossary.bridge import QueryBridge
from src.glossary.loader import SEED_PATH, load_yaml


async def _run(args: argparse.Namespace) -> int:
    from src.database.session import build_engine, build_sessionmaker
    from src.repositories import glossary_repo

    engine = build_engine(get_settings())
    try:
        async with build_sessionmaker(engine)() as session:
            if args.command == "load":
                version, terms = load_yaml(args.path)
                async with session.begin():
                    print(json.dumps({"version": version, **await glossary_repo.replace_all(session, version, terms)}))
            else:
                bridge = QueryBridge(await glossary_repo.load_terms(session))
                expanded, matches = bridge.expand(args.query)
                print(json.dumps({"expanded": expanded, "matches": [m.term.term_id for m in matches]}, ensure_ascii=False))
        return 0
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m src.glossary.cli")
    sub = p.add_subparsers(dest="command", required=True)
    load = sub.add_parser("load", help="Load the seed file into the database")
    load.add_argument("path", nargs="?", type=Path, default=SEED_PATH)
    m = sub.add_parser("match", help="Show how a query is expanded")
    m.add_argument("query")
    return asyncio.run(_run(p.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
