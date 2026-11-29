from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.errors import NotFoundError
from src.database.models import Asset
from src.repositories import asset_repo

log = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class AssetView:
    asset: Asset
    chunk_ids: list[uuid.UUID]


async def get_asset(session: AsyncSession, asset_id: uuid.UUID) -> AssetView:
    asset = await asset_repo.get_asset(session, asset_id)
    if asset is None:
        raise NotFoundError(f"Asset {asset_id} not found")
    return AssetView(asset=asset, chunk_ids=await asset_repo.linked_chunk_ids(session, asset_id))


def resolve_file(asset: Asset, storage_dir: Path) -> Path:
    """Absolute path of the asset's file, guaranteed to stay inside storage_dir.

    `storage_path` comes from our own ingest, but it is still data read from
    the database: a value like "../../.env" must never be served. Resolving
    (which also follows symlinks) and checking the prefix closes that door.
    Escapes are reported as "not found" so the response reveals nothing.
    """
    root = storage_dir.resolve()
    path = (root / asset.storage_path).resolve()
    if not path.is_relative_to(root):
        log.warning("Asset %s points outside storage_dir: %r", asset.asset_id, asset.storage_path)
        raise NotFoundError(f"File for asset {asset.asset_id} not found")
    if not path.is_file():
        raise NotFoundError(f"File for asset {asset.asset_id} not found")
    return path
