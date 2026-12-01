from __future__ import annotations

import uuid
from datetime import datetime

from src.database.models import DocStatus, PostureGroup
from src.schemas.common import FromOrm


class DocumentOut(FromOrm):
    document_id: uuid.UUID
    source_id: str
    file_path: str
    title: str | None
    posture_group: PostureGroup | None
    book_page_start: int | None
    page_count: int
    status: DocStatus
    pipeline_version: str
    ingested_at: datetime
    chunk_count: int = 0
    asset_count: int = 0
