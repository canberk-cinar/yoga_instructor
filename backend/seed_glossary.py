"""Load seeds/glossary.yaml into the glossary tables (idempotent; reviewer decisions are kept).

python seed_glossary.py [path]
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import glossary as glossary_db
from src.services.glossary.loader import SEED_PATH, load_yaml


async def main(path: Path) -> None:
    version, terms = load_yaml(path)
    try:
        async with SessionLocal() as db:
            print(json.dumps({"version": version, **await glossary_db.replace_all(db, version, terms)}))
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]) if len(sys.argv) > 1 else SEED_PATH))
