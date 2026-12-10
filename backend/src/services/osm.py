"""OpenStreetMap gyms via the Overpass API: query building and response parsing (pure; the HTTP call
lives in scripts/import_osm_gyms.py). Data © OpenStreetMap contributors, ODbL."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# What counts as a place to train
_FILTERS = (
    '["leisure"="fitness_centre"]',
    '["leisure"="sports_centre"]["sport"~"fitness|yoga|pilates|boxing|martial_arts|crossfit|gymnastics|climbing"]',
    '["sport"~"^(yoga|pilates|crossfit)$"]',
)
_KEEP_TAGS = ("opening_hours", "website", "phone", "contact:phone", "contact:website", "sport", "fee", "wheelchair")


@dataclass(frozen=True)
class GymDraft:
    osm_type: str
    osm_id: int
    name: str
    kind: str
    lat: float
    lon: float
    address: str | None
    district: str | None
    city: str | None
    tags: dict[str, str] = field(default_factory=dict)


def bbox_query(south: float, west: float, north: float, east: float, timeout: int = 60) -> str:
    """One Overpass request for every gym-like place in the box (nodes, ways and relations, with centres)."""
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        raise ValueError("invalid bounding box")
    box = f"({south},{west},{north},{east})"
    parts = "".join(f"nwr{f}{box};" for f in _FILTERS)
    return f"[out:json][timeout:{timeout}];({parts});out center tags;"


def _address(tags: dict[str, str]) -> str | None:
    street = " ".join(x for x in (tags.get("addr:street"), tags.get("addr:housenumber")) if x)
    parts = [p for p in (street, tags.get("addr:suburb") or tags.get("addr:district")) if p]
    return ", ".join(parts)[:240] or None


def parse(payload: dict[str, Any], default_city: str | None = None) -> list[GymDraft]:
    """Overpass JSON → drafts. Unnamed places and elements without coordinates are skipped; a place
    tagged both as a node and a way keeps its first appearance."""
    out: list[GymDraft] = []
    seen: set[tuple[str, int]] = set()
    for el in payload.get("elements", []):
        tags: dict[str, str] = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name:
            continue
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lon = el.get("lon", (el.get("center") or {}).get("lon"))
        if lat is None or lon is None:
            continue
        key = (str(el.get("type")), int(el["id"]))
        if key in seen:
            continue
        seen.add(key)
        sport = tags.get("sport", "")
        kind = tags.get("leisure") or (sport.split(";")[0] if sport else "fitness_centre")
        out.append(
            GymDraft(
                osm_type=key[0], osm_id=key[1], name=name[:160], kind=kind[:40], lat=float(lat), lon=float(lon),
                address=_address(tags),
                district=(tags.get("addr:district") or tags.get("addr:suburb") or None),
                city=(tags.get("addr:city") or tags.get("addr:province") or default_city),
                tags={k: v[:200] for k, v in tags.items() if k in _KEEP_TAGS},
            )
        )  # fmt: skip
    return out
