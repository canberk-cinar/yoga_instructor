"""Import gyms from OpenStreetMap with one Overpass request per area, and store them in `gyms`.

    python -m scripts.import_osm_gyms --preset istanbul
    python -m scripts.import_osm_gyms --bbox 40.97,29.01,41.00,29.05 --city İstanbul
    python -m scripts.import_osm_gyms --from-file overpass.json --city İstanbul   # offline / tests

Re-running refreshes the same places (matched by OSM id). Data © OpenStreetMap contributors, ODbL:
the app shows the attribution wherever gyms appear. Respect the Overpass usage policy: one request
per run, a generic User-Agent, no tight loops.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx

from src.database.db import SessionLocal, dispose_engine
from src.database.db_services import gyms as gyms_db
from src.services.osm import bbox_query, parse

ENDPOINT = "https://overpass-api.de/api/interpreter"
USER_AGENT = "forma-gym-import/1.0"
# south, west, north, east
PRESETS: dict[str, tuple[tuple[float, float, float, float], str]] = {
    "istanbul": ((40.80, 28.60, 41.25, 29.45), "İstanbul"),
    "ankara": ((39.80, 32.60, 40.05, 33.00), "Ankara"),
    "izmir": ((38.30, 26.95, 38.55, 27.30), "İzmir"),
    "kadikoy": ((40.96, 29.01, 41.01, 29.10), "İstanbul"),
}


class OverpassUnavailable(RuntimeError):
    """The server is busy or answered something other than JSON; try later or another endpoint."""


def fetch(query: str, endpoint: str = ENDPOINT) -> dict:
    """The single HTTP call."""
    r = httpx.post(endpoint, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=180)
    if r.status_code in (429, 502, 503, 504):
        raise OverpassUnavailable(f"Overpass is busy (HTTP {r.status_code}); try again in a few minutes")
    r.raise_for_status()
    try:
        return r.json()
    except ValueError:
        raise OverpassUnavailable("Overpass did not return JSON (often a busy-server page)") from None


async def store(payload: dict, city: str | None) -> int:
    drafts = parse(payload, default_city=city)
    try:
        async with SessionLocal() as db:
            return await gyms_db.upsert_osm(db, drafts)
    finally:
        await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--preset", choices=sorted(PRESETS))
    src.add_argument("--bbox", help="south,west,north,east")
    src.add_argument("--from-file", type=Path, help="a saved Overpass JSON response")
    ap.add_argument("--city", help="city name for places without addr:city")
    ap.add_argument("--endpoint", default=ENDPOINT)
    ap.add_argument("--save", type=Path, help="also write the raw response here")
    ap.add_argument("--dry-run", action="store_true", help="fetch and parse, do not write")
    args = ap.parse_args(argv)

    city = args.city
    if args.from_file:
        payload = json.loads(args.from_file.read_text(encoding="utf-8"))
    else:
        if args.preset:
            box, city = PRESETS[args.preset][0], city or PRESETS[args.preset][1]
        else:
            box = tuple(float(x) for x in args.bbox.split(","))  # type: ignore[assignment]
        try:
            payload = fetch(bbox_query(*box), args.endpoint)
        except OverpassUnavailable as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 3
        if args.save:
            args.save.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    drafts = parse(payload, default_city=city)
    print(f"parsed {len(drafts)} named places")
    if args.dry_run:
        return 0
    n = asyncio.run(store(payload, city))
    print(f"stored {n} gyms (© OpenStreetMap contributors, ODbL)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
