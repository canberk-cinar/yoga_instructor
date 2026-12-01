"""Show how the glossary bridge expands a query (reads the glossary tables).

    python -m scripts.glossary "Tekne pozu hangi seviyede?"
Loading the seed file: python seed_glossary.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import glossary as glossary_db
from src.services.glossary.bridge import QueryBridge


async def _run(query: str) -> int:
    try:
        async with SessionLocal() as db:
            bridge = QueryBridge(await glossary_db.load_terms(db))
    finally:
        await dispose_engine()
    expanded, matches = bridge.expand(query)
    print(json.dumps({"expanded": expanded, "matches": [m.term.term_id for m in matches]}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.glossary")
    p.add_argument("query")
    return asyncio.run(_run(p.parse_args(argv).query))


if __name__ == "__main__":
    sys.exit(main())
