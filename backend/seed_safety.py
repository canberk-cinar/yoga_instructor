"""Load the safety layer's seeds (idempotent; reviewer decisions are kept):

1. seeds/risk_tags.yaml -> glossary.risk_tags
2. seeds/contraindication_rules.yaml (design matrix) + rule candidates extracted from the
   corpus' safety chunks -> contraindication_rules, all pending.

Needs the glossary, the conditions and the ingested corpus:  python seed_safety.py
"""

from __future__ import annotations

import asyncio

from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import chunk as chunk_db
from src.database.db_services import condition as condition_db
from src.database.db_services import safety as safety_db
from src.services.glossary.bridge import normalize
from src.services.privacy.conditions import ConditionCoder
from src.services.safety.extract import extract
from src.services.safety.seeds import load_risk_tag_seed, matrix_rules, matrix_sources, rule_id


async def main() -> None:
    try:
        async with SessionLocal() as db:
            high, by_term = load_risk_tag_seed()
            n = await safety_db.replace_risk_tags(db, by_term)
            print(f"risk tags: {n} terms tagged; high-risk tags: {sorted(high)}")

            matrix = matrix_rules()
            paths = matrix_sources()
            chunk_paths = [(str(cid), tuple(path)) for cid, path in await chunk_db.active_section_paths(db)]
            for row in matrix:
                if source := paths.get(row["rule_id"]):
                    row["source_chunk_ids"] = [cid for cid, path in chunk_paths if path[: len(source)] == source]
                    if not row["source_chunk_ids"]:
                        print(f"warning: source section not ingested: {' > '.join(source)}")
            coder = ConditionCoder(await condition_db.load_conditions(db))
            chunks = await safety_db.list_safety_chunks(db)
            poses = {normalize(name): t for t, name in (await safety_db.asana_display_names(db)).items() if name}
            cands, skipped = extract(chunks, coder, poses)
            corpus = [
                {
                    "rule_id": rule_id("corpus", c.condition, c.term_id, c.action, c.chunk_id),
                    "condition_code": c.condition,
                    "term_id": c.term_id,
                    "risk_tag": None,
                    "action": c.action,
                    "basis": "corpus",
                    "evidence_text": c.sentence,
                    "source_chunk_ids": [c.chunk_id],
                }
                for c in cands
            ]
            await safety_db.upsert_rules(db, matrix + corpus)
    finally:
        await dispose_engine()
    print(
        f"rules: {len(matrix)} from the seed file + {len(cands)} corpus candidates from {len(chunks)} safety chunks "
        f"(all pending); skipped (pose not in glossary): {sorted(set(skipped))}"
    )
    for c in cands:
        print(f"  {c.condition:26} {c.action:8} {c.term_id:22} {c.sentence[:90]}")


if __name__ == "__main__":
    asyncio.run(main())
