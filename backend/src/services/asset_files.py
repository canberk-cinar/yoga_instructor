"""Asset files on disk (pure path logic, no DB)."""

from __future__ import annotations

import logging
from pathlib import Path

from src.shared.errors import NotFoundError

log = logging.getLogger(__name__)


def resolve_file(asset_id: object, storage_path: str, storage_dir: Path) -> Path:
    """Absolute path of the asset's file, guaranteed to stay inside storage_dir.

    `storage_path` comes from our own ingest, but it is still data read from the
    database: a value like "../../.env" must never be served. Resolving (which also
    follows symlinks) and checking the prefix closes that door. Escapes are reported as
    "not found" so the response reveals nothing.
    """
    root = storage_dir.resolve()
    path = (root / storage_path).resolve()
    if not path.is_relative_to(root):
        log.warning("Asset %s points outside storage_dir: %r", asset_id, storage_path)
        raise NotFoundError(f"File for asset {asset_id} not found")
    if not path.is_file():
        raise NotFoundError(f"File for asset {asset_id} not found")
    return path
