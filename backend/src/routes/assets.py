from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from src.auth.dependencies import require_admin
from src.database.db_services import asset as asset_db
from src.database.models import Asset
from src.routes.deps import DbDep, SettingsDep
from src.schemas.asset import AssetDetailOut, AssetOut
from src.services.asset_files import resolve_file
from src.shared.errors import NotFoundError

router = APIRouter(prefix="/api/v1/assets", tags=["assets"], dependencies=[Depends(require_admin)])


def asset_out(asset: Asset) -> AssetOut:
    out = AssetOut.model_validate(asset)
    out.file_url = f"/api/v1/assets/{asset.asset_id}/file"
    return out


async def _get(db, asset_id: uuid.UUID) -> Asset:
    asset = await asset_db.get_asset(db, asset_id)
    if asset is None:
        raise NotFoundError(f"Asset {asset_id} not found")
    return asset


@router.get("/{asset_id}", response_model=AssetDetailOut)
async def get_asset(db: DbDep, asset_id: uuid.UUID) -> AssetDetailOut:
    asset = await _get(db, asset_id)
    return AssetDetailOut(**asset_out(asset).model_dump(), chunk_ids=await asset_db.linked_chunk_ids(db, asset_id))


@router.get("/{asset_id}/file", response_class=FileResponse, responses={200: {"content": {"image/png": {}}}})
async def get_asset_file(db: DbDep, settings: SettingsDep, asset_id: uuid.UUID) -> FileResponse:
    # Source figures are copyrighted (assets.user_visible = false): this stays an admin-only
    # route; end-user features will serve generated illustrations instead.
    asset = await _get(db, asset_id)
    path = resolve_file(asset.asset_id, asset.storage_path, settings.storage_dir)
    return FileResponse(path, media_type=asset.mime, headers={"Cache-Control": "private, max-age=3600"})
