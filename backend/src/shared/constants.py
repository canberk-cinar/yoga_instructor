"""Canonical option lists: one source of truth for schemas, services and the API."""

from typing import Literal, get_args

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

# Monitoring and feedback (Phase 19). Fixed choices only: free text could carry health data.
Language = Literal["tr", "en"]
FeedbackKind = Literal["up", "down", "discomfort"]
FeedbackReason = Literal["wrong", "unsafe", "unclear", "not_answered", "other"]
BodyArea = Literal["neck", "shoulder", "wrist", "upper_back", "lower_back", "hip", "knee", "ankle", "other"]
Severity = Literal["mild", "severe"]
FEEDBACK_KINDS = get_args(FeedbackKind)
FEEDBACK_REASONS = get_args(FeedbackReason)
BODY_AREAS = get_args(BodyArea)
SEVERITIES = get_args(Severity)
MONITORING_RETENTION_DAYS = 90
# DRAFT texts, pending medical review.
DISCOMFORT_ADVICE = {
    "mild": {
        "tr": "Bu duruşu bırak ve dinlen. Rahatsızlık geçmezse ya da tekrarlarsa bir sağlık profesyoneline danış.",
        "en": "Stop this pose and rest. If the discomfort stays or comes back, see a health professional.",
    },
    "severe": {
        "tr": "Pratiği hemen bırak. Ağrı şiddetliyse, uyuşma ya da güç kaybı varsa **112**'yi ara; aksi halde bugün bir hekime başvur.",
        "en": "Stop practising now. If the pain is severe, or there is numbness or weakness, call your local emergency number (**112** in Türkiye and the EU, **911** in the US); otherwise see a doctor today.",
    },
}
