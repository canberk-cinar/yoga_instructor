from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from src.schemas.common import FromOrm


class RegisterIn(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=10, max_length=128)
    accept_terms: Literal[True] = Field(description="Must be true: the user accepted the terms of use")


class LoginIn(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=2048)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")


class UserOut(FromOrm):
    user_id: uuid.UUID
    email: str
    role: str
    expertise: str | None = None
    created_at: datetime
