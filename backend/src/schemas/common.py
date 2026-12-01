"""Shared DTO pieces. ORM objects never leave the API: responses are built from these
models (`from_attributes=True`), so the HTTP contract stays stable when columns change."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class FromOrm(BaseModel):
    model_config = ConfigDict(from_attributes=True)
