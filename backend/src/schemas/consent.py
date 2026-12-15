from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConsentTextOut(BaseModel):
    scope: str
    version: str
    lang: str
    sha256: str
    text: str


class ConsentGrantIn(BaseModel):
    scope: str = Field(pattern=r"^(health_data|cross_border_llm)$")  # constants.CONSENT_SCOPES
    text_version: str = Field(min_length=1, max_length=50)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ConsentStatusOut(BaseModel):
    user_id: uuid.UUID
    scopes: dict[str, dict[str, Any]] = Field(description="active consents per scope: text_version, granted_at")
    health_processing_allowed: bool


class ErasureOut(BaseModel):
    withdrawn: int
    threads_deleted: int


class ArchiveOut(BaseModel):
    purge_at: datetime = Field(description="The account is erased for good at this time unless the user signs in first")
    store_subscription: bool = Field(description="A subscription bought in an app store keeps renewing there")


class ConsentHistoryOut(BaseModel):
    model_config = {"from_attributes": True}

    scope: str
    text_version: str
    granted_at: datetime
    withdrawn_at: datetime | None
