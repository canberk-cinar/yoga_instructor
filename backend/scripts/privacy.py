"""Show what of a message would leave the system (seed file only, no DB).

    python -m scripts.privacy "Tansiyonum yüksek, baş duruşu yapabilir miyim?" [--consent]
Loading the conditions: python seed_conditions.py
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from src.services.privacy.conditions import ConditionCoder, load_seed
from src.services.privacy.egress import prepare_outbound


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.privacy")
    p.add_argument("text")
    p.add_argument("--consent", action="store_true")
    a = p.parse_args(argv)
    out = prepare_outbound(a.text, ConditionCoder(load_seed()[1]), a.consent)
    print(json.dumps(asdict(out), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
