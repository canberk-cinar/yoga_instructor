"""What the agent needs from the safety layer at run time (loaded once at startup)."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.services.safety.engine import Rule, ScreenResult, screen


@dataclass(slots=True)
class SafetyData:
    rules: list[Rule]
    practice_tags: dict[str, set[str]]  # glossary term_id -> risk tags
    high_risk: set[str]
    use_pending: bool = False  # development only; production uses approved rules only
    names: dict[str, dict[str, str]] = field(default_factory=dict)  # term_id -> {"tr": .., "en": ..}
    # warning_key -> Turkish text, approved by a health professional (four-eyes). Only these
    # texts are ever shown to users; pending or rejected ones never leave the review panel.
    warnings: dict[str, str] = field(default_factory=dict)

    def screen(self, conditions: list[str], term_ids: list[str]) -> ScreenResult:
        practices = {t: self.practice_tags.get(t, set()) for t in dict.fromkeys(term_ids)}
        return screen(conditions, practices, self.rules, self.high_risk, use_pending=self.use_pending)

    def warning(self, key: str) -> str | None:
        return self.warnings.get(key)

    def name(self, term_id: str, lang: str) -> str:
        return self.names.get(term_id, {}).get(lang) or term_id
