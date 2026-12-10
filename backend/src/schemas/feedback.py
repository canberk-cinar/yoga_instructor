from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel, model_validator

from src.shared.constants import BodyArea, FeedbackKind, FeedbackReason, Language, Severity


class FeedbackIn(BaseModel):
    turn_id: uuid.UUID | None = None
    kind: FeedbackKind
    reason: FeedbackReason | None = None
    body_area: BodyArea | None = None
    severity: Severity | None = None
    language: Language = "tr"

    @model_validator(mode="after")
    def fields_match_the_kind(self) -> FeedbackIn:
        if self.kind == "discomfort":
            if self.body_area is None or self.severity is None or self.reason is not None:
                raise ValueError("a discomfort report needs body_area and severity, and no reason")
            return self
        if self.turn_id is None:
            raise ValueError("a rating needs the turn_id of the reply")
        if self.body_area or self.severity or (self.reason and self.kind != "down"):
            raise ValueError("only a 'down' rating takes a reason; body_area and severity are for discomfort")
        return self


class FeedbackOut(BaseModel):
    advice: str | None = None


class GuardCount(BaseModel):
    status: str
    source: str
    count: int


class DiscomfortCount(BaseModel):
    body_area: str
    severity: str
    count: int


class Percentiles(BaseModel):
    p50: int
    p95: int


class MetricsOut(BaseModel):
    since: date
    turns: int
    reply_kinds: dict[str, int]
    coaches: dict[str, int]
    languages: dict[str, int]
    abstain_reasons: dict[str, int]
    guard: list[GuardCount]
    retrieval_retries: int
    turns_with_errors: int
    errors_by_node: dict[str, int]
    removed_claims: int
    duration_ms: Percentiles
    ratings: dict[str, int]
    down_reasons: dict[str, int]
    discomfort: list[DiscomfortCount]
