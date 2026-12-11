"""What a user may do, from their plan (pure)."""

from __future__ import annotations

from dataclasses import dataclass

from src.shared.errors import ForbiddenError
from src.shared.plans import FREE_PLAN, PLANS


class FeatureLocked(ForbiddenError):
    """403: the feature needs a paid plan. The detail names the feature for the client."""


@dataclass(frozen=True, slots=True)
class Entitlements:
    plan: str
    features: frozenset[str]
    ai_daily: int

    def require(self, feature: str) -> None:
        if feature not in self.features:
            raise FeatureLocked(f"feature_locked:{feature}")


def entitlements(
    plan: str | None,
    *,
    free_ai_daily: int,
    plan_features: frozenset[str] | None = None,
    overrides: dict[str, bool] | None = None,
) -> Entitlements:
    """`plan` None = the member's free plan. The free AI limit comes from settings (operator knob).
    `plan_features` = the plan's features as edited in the admin panel (defaults: shared/plans.py);
    `overrides` = per-user exceptions (True grants, False revokes)."""
    slug = plan or FREE_PLAN["member"]
    spec = PLANS[slug]
    ai = free_ai_daily if not spec["paid"] and spec["audience"] == "member" else int(spec["ai_daily"])
    features = set(spec["features"] if plan_features is None else plan_features)
    for feature, on in (overrides or {}).items():
        if on:
            features.add(feature)
        else:
            features.discard(feature)
    return Entitlements(slug, frozenset(features), ai)
