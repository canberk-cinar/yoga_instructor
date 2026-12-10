"""Write the API's OpenAPI document for the frontend's generated types.

    python -m scripts.export_openapi          # writes ../frontend/packages/shared/openapi.json
    python -m scripts.export_openapi --check  # exit 1 if that file is stale

The frontend then runs `npm run gen:api`. tests/unit/test_openapi_export.py fails when the committed
document no longer matches the app, so an API change cannot silently break the web client's types.
"""

from __future__ import annotations

import argparse
import json
import sys

from src.config import BACKEND_DIR

TARGET = BACKEND_DIR.parent / "frontend" / "packages" / "shared" / "openapi.json"


def render() -> str:
    from main import create_app

    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only compare, do not write")
    args = parser.parse_args()
    doc = render()
    if args.check:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != doc:
            print(f"{TARGET} is stale: run python -m scripts.export_openapi", file=sys.stderr)
            return 1
        print("openapi.json is up to date")
        return 0
    TARGET.write_text(doc, encoding="utf-8")
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
