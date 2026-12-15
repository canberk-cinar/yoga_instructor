from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, computed_field, field_validator

from src.schemas.common import FromOrm

PASSWORD = Field(min_length=10, max_length=128, description="10–128 characters")


class RegisterIn(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = PASSWORD
    accept_terms: Literal[True] = Field(description="Must be true: the user accepted the terms of use")
    display_name: str | None = Field(None, min_length=2, max_length=80)
    signup_intent: Literal["member", "trainer"] = Field(
        "member", description="'trainer' leads to the trainer application later; the account is a member"
    )
    marketing_opt_in: bool = False

    @field_validator("display_name")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return " ".join(v.split()) if v else v


class LoginIn(BaseModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=2048)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str | None = Field(
        description="Null when the client asked for cookie transport (X-Auth-Transport: cookie)"
    )
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds")
    restored: bool = Field(default=False, description="The sign-in restored an account that was waiting for deletion")


class VerifyEmailIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class ForgotPasswordIn(BaseModel):
    email: EmailStr = Field(max_length=255)


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = PASSWORD


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = PASSWORD


class EraseNowIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class UserOut(FromOrm):
    user_id: uuid.UUID
    email: str
    display_name: str | None = None
    role: str
    expertise: str | None = None
    email_verified_at: datetime | None = None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


class SessionOut(BaseModel):
    session_id: uuid.UUID = Field(description="The login (refresh-token family)")
    device: str | None
    last_active_at: datetime
    current: bool
