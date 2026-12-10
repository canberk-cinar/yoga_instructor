"""Pure rules for trainer applications: national ID checksum, expertise slugs, document types."""

from __future__ import annotations

from functools import lru_cache

from src.shared.catalog import BRANCHES

DOCUMENT_TYPES = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}
# magic bytes: the declared type must match the content
_MAGIC = {"pdf": b"%PDF-", "jpg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n"}


def valid_national_id(value: str) -> bool:
    """Turkish T.C. kimlik no: 11 digits, no leading zero, two check digits."""
    if len(value) != 11 or not value.isdigit() or value[0] == "0":
        return False
    d = [int(c) for c in value]
    odd, even = sum(d[0:9:2]), sum(d[1:8:2])
    return (odd * 7 - even) % 10 == d[9] and sum(d[:10]) % 10 == d[10]


@lru_cache(maxsize=1)
def expertise_slugs() -> frozenset[str]:
    out: set[str] = set()
    for b in BRANCHES:
        out.add(b["slug"])
        out.update(f"{b['slug']}:{v['slug']}" for v in b.get("variants", []))
    return frozenset(out)


def unknown_branches(branches: list[str]) -> list[str]:
    return [b for b in branches if b not in expertise_slugs()]


def document_extension(content_type: str, data: bytes) -> str | None:
    """The file extension when the declared type is allowed and the bytes really are that type."""
    ext = DOCUMENT_TYPES.get(content_type)
    if ext is None or not data.startswith(_MAGIC[ext]):
        return None
    return ext
