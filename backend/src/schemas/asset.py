from __future__ import annotations

import uuid

from src.schemas.common import FromOrm


class AssetOut(FromOrm):
    asset_id: uuid.UUID
    document_id: uuid.UUID | None
    page: int | None
    bbox: dict[str, float] | None
    width: int | None
    height: int | None
    dpi: int | None
    labels: list[str]
    caption: str | None
    figure_class: str | None
    asana_sanskrit: str | None
    variation: str | None
    file_url: str = ""  # filled by the router: /api/v1/assets/{id}/file


class AssetDetailOut(AssetOut):
    chunk_ids: list[uuid.UUID]
