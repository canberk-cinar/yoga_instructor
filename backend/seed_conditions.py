"""Load seeds/conditions.yaml into `conditions` (idempotent; review_status is kept).

python seed_conditions.py
"""

from __future__ import annotations

import asyncio

from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import condition as condition_db
from src.services.privacy.conditions import load_seed


async def main() -> None:
    version, conditions = load_seed()
    try:
        async with SessionLocal() as db:
            n = await condition_db.upsert_conditions(db, version, conditions)
    finally:
        await dispose_engine()
    print(f"conditions: {n} upserted (seed version {version}, {sum(c.is_red_flag for c in conditions)} red flags)")


if __name__ == "__main__":
    asyncio.run(main())
