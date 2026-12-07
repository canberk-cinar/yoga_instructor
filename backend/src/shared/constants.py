"""Canonical option lists: one source of truth for schemas, services and the API."""

SEARCH_MODES = ("lexical", "semantic", "hybrid")
EVAL_SEARCH_MODES = (*SEARCH_MODES, "lexical_any")  # lexical_any: the hybrid lexical leg alone (eval only)

CONSENT_SCOPES = ("health_data", "cross_border_llm")  # both needed before health text is processed
LEVELS = ("beginner", "intermediate", "advanced")
GOALS = ("flexibility", "strength", "stress", "sleep", "back", "balance", "general")
RULE_ACTIONS = ("refer", "exclude", "modify", "caution")  # most restrictive first

# Safe mode (../../plan.md §8.9): poses with these tags never enter a lesson plan.
SAFE_MODE_EXCLUDED_TAGS = frozenset(
    {
        "inversion",
        "deep_backbend",
        "deep_forward_bend",
        "deep_twist",
        "breath_retention",
        "forceful_breathing",
        "heated",
        "arm_balance",
        "neck_load",
        "head_below_heart",
    }
)

# Expert review (Phase 14): which expertise may decide on which target type.
REVIEW_TARGETS = ("rule", "warning", "condition", "glossary")
REVIEW_EXPERTISE = {
    "rule": "health_professional",
    "warning": "health_professional",
    "condition": "health_professional",
    "glossary": "yoga_teacher",  # Turkish pose names and aliases
}
DECISION_STATUS = {"approve": "approved", "reject": "rejected", "request_changes": "needs_changes"}

# Shown in front of a citation so an official health source is not read as the yoga book.
SOURCE_LABELS = {"nccih-yoga-for-health": "NIH / NCCIH"}
