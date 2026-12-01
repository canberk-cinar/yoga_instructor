"""python -m src.privacy.cli load-conditions | code "<text>" [--consent]"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict

from src.privacy.conditions import ConditionCoder, load_seed
from src.privacy.egress import prepare_outbound


async def _load() -> None:
    from src.config import get_settings
    from src.database.session import build_engine, build_sessionmaker
    from src.privacy.repo import upsert_conditions

    version, conditions = load_seed()
    engine = build_engine(get_settings())
    try:
        async with build_sessionmaker(engine)() as s, s.begin():
            n = await upsert_conditions(s, version, conditions)
    finally:
        await engine.dispose()
    print(f"conditions: {n} upserted (seed version {version}, {sum(c.is_red_flag for c in conditions)} red flags)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m src.privacy.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load-conditions")
    c = sub.add_parser("code", help="show what would leave the system for a message (seed file, no DB)")
    c.add_argument("text")
    c.add_argument("--consent", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "load-conditions":
        asyncio.run(_load())
    else:
        out = prepare_outbound(args.text, ConditionCoder(load_seed()[1]), args.consent)
        print(json.dumps(asdict(out), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
