"""Choice lists for the clients (onboarding, settings, equipment, branches): one source of truth."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response

from src.shared.catalog import catalog as build_catalog

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])


@router.get("")
async def get_catalog(response: Response) -> dict[str, Any]:
    """Public and static per release: cacheable for an hour."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return build_catalog()
