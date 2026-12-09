from __future__ import annotations

from pydantic import BaseModel, Field


class CoachOut(BaseModel):
    slug: str
    name: str
    focus: dict[str, str] = Field(description="language -> short label for the card")
    description: dict[str, str] = Field(description="language -> card text")
    ready: bool = Field(description="false: no sources for this coach yet; it answers that it is not ready")
    personal_health: bool = Field(description="uses the user's health conditions (consent flow applies)")
    lesson_plans: bool
