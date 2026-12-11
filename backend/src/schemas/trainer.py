from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from src.schemas.booking import GymBrief
from src.schemas.shorts import PortfolioClipOut

Place = Literal["online", "in_person", "both"]
DocKind = Literal["id_front", "id_back", "certificate"]


class DocumentOut(BaseModel):
    model_config = {"from_attributes": True}

    document_id: uuid.UUID
    kind: str
    title: str
    content_type: str
    size_bytes: int
    verified: bool


class ApplicationIn(BaseModel):
    legal_name: str = Field(min_length=3, max_length=120)
    national_id: str = Field(min_length=11, max_length=11, description="T.C. kimlik no; stored encrypted")
    branches: list[str] = Field(min_length=1, max_length=12)
    experience_years: int = Field(ge=0, le=60)
    bio: str = Field(min_length=20, max_length=400)
    place: Place
    city: str | None = Field(default=None, max_length=60)
    document_ids: list[uuid.UUID] = Field(min_length=3, max_length=12)
    accept_terms: Literal[True]
    accept_data: Literal[True]
    accept_conduct: Literal[True]

    @field_validator("legal_name", "bio", "city")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v


class TrainerStatusOut(BaseModel):
    """Where the user stands as a trainer: drives trainer mode in the apps."""

    status: Literal["none", "pending", "approved", "rejected"]
    reason: str | None = None
    submitted_at: datetime | None = None
    published: bool = False


class TrainerProfileOut(BaseModel):
    model_config = {"from_attributes": True}

    user_id: uuid.UUID
    display_name: str
    headline: str
    bio: str
    branches: list[str]
    experience_years: int
    place: str
    city: str | None
    has_photo: bool = False
    published: bool
    certificates: list[str] = []
    price_online: int | None = None
    price_in_person: int | None = None
    rating_avg: float | None = None
    rating_count: int = 0
    lessons: int = 0
    gyms: list[GymBrief] = []
    shorts: list[PortfolioClipOut] = []  # portfolio clips (W9b), only on the single-profile endpoint


class TrainerProfileIn(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    headline: str | None = Field(default=None, max_length=120)
    bio: str | None = Field(default=None, max_length=1200)
    branches: list[str] | None = Field(default=None, min_length=1, max_length=12)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    place: Place | None = None
    city: str | None = Field(default=None, max_length=60)
    published: bool | None = None
    price_online: int | None = Field(default=None, ge=50, le=20000)
    price_in_person: int | None = Field(default=None, ge=50, le=20000)


class ApplicationAdminOut(BaseModel):
    application_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    legal_name: str
    branches: list[str]
    experience_years: int
    place: str
    city: str | None
    status: str
    submitted_at: datetime
    decided_at: datetime | None


class ApplicationDetailOut(ApplicationAdminOut):
    national_id: str | None = Field(description="Decrypted for the reviewer; null after the retention period")
    bio: str
    decision_reason: str | None
    documents: list[DocumentOut]


class DecisionIn(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=400)


class StartConversationIn(BaseModel):
    trainer_id: uuid.UUID


class ConversationOut(BaseModel):
    conversation_id: uuid.UUID
    role: Literal["member", "trainer"]
    other_id: uuid.UUID
    other_name: str
    last_body: str | None
    last_message_at: datetime | None
    unread: bool


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Message is empty")
        return v.strip()


class MessageOut(BaseModel):
    message_id: uuid.UUID
    mine: bool
    body: str
    created_at: datetime
