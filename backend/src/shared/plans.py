"""Plans and what each one unlocks: the one source for the backend checks and the pricing screens.

Prices are display data (TRY, VAT included); no payment is taken until a provider is integrated
(W8). Until then a plan can only be started as a free 7-day trial, once per account and audience.
"""

from __future__ import annotations

from typing import Any, Final, Literal

Audience = Literal["member", "trainer"]
TRIAL_DAYS: Final = 7

# Feature keys checked by the backend.
PROGRAM_CHAT: Final = "program_chat"  # swap exercises in the program ("sohbetle düzenle")
EQUIPMENT_PROGRAM: Final = "equipment_program"  # home program written from the user's equipment
SHORTS: Final = "shorts"
ANIMATION: Final = "animation"
PRIORITY_LISTING: Final = "priority_listing"

# Features a plan can switch on (the admin panel's matrix). `enforced` = checked by the backend today;
# the trainer studio features are gated once the studio exists (W9).
FEATURES: Final[dict[str, dict[str, Any]]] = {
    PROGRAM_CHAT: {"audience": "member", "label": "Programı sohbetle düzenleme", "enforced": True},
    EQUIPMENT_PROGRAM: {"audience": "member", "label": "Evdeki ekipmana göre program", "enforced": True},
    SHORTS: {"audience": "trainer", "label": "Shorts stüdyosu (AI kırpma)", "enforced": False},
    ANIMATION: {"audience": "trainer", "label": "Animasyon stüdyosu", "enforced": False},
    PRIORITY_LISTING: {"audience": "trainer", "label": "Öncelikli listeleme", "enforced": False},
}

PLANS: Final[dict[str, dict[str, Any]]] = {
    "free": {
        "audience": "member", "name": "Ücretsiz", "paid": False, "price_month": 0, "price_year": 0,
        "ai_daily": 10, "features": [],
    },
    "premium": {
        "audience": "member", "name": "Premium", "paid": True, "price_month": 149, "price_year": 1199,
        "ai_daily": 100, "features": [PROGRAM_CHAT, EQUIPMENT_PROGRAM],
    },
    "standard": {
        "audience": "trainer", "name": "Standart", "paid": False, "price_month": 0, "price_year": 0,
        "ai_daily": 30, "commission_pct": 15, "features": [],
    },
    "pro": {
        "audience": "trainer", "name": "Pro", "paid": True, "price_month": 399, "price_year": 3790,
        "ai_daily": 300, "commission_pct": 8, "features": [SHORTS, ANIMATION, PRIORITY_LISTING],
    },
}  # fmt: skip

FREE_PLAN: Final = {"member": "free", "trainer": "standard"}

# App store products (as named in App Store Connect / Play Console): product id -> (plan, period).
STORE: Final = "revenuecat"
STORE_PRODUCTS: Final[dict[str, tuple[str, str]]] = {
    "forma_premium_month": ("premium", "month"),
    "forma_premium_year": ("premium", "year"),
    "forma_pro_month": ("pro", "month"),
    "forma_pro_year": ("pro", "year"),
}

# Rows of the comparison table (design: PlanPricing): label, key or None for "in every plan".
COMPARISON: Final[dict[str, list[dict[str, Any]]]] = {
    "member": [
        {"label": "AI koç sohbeti", "feature": None, "free_note": "günde 10 mesaj", "paid_note": "günde 100 mesaj"},
        {"label": "Aylık program", "feature": None},
        {"label": "Keşfet (salon haritası)", "feature": None},
        {"label": "Hareket yardımı", "feature": None},
        {"label": "Hoca portfolyolarını görme", "feature": None},
        {"label": "Programı sohbetle düzenleme", "feature": PROGRAM_CHAT},
        {"label": "Evdeki ekipmana göre program", "feature": EQUIPMENT_PROGRAM},
        {"label": "Canlı ders rezervasyonu", "feature": None},
        {"label": "Grup derslerine katılma", "feature": None},
    ],
    "trainer": [
        {"label": "Takvim ve randevu", "feature": None},
        {"label": "Portfolyo editörü", "feature": None},
        {"label": "Grup dersi açma", "feature": None},
        {"label": "Hazır AI dersleri", "feature": None},
        {"label": "Ders asistanı (AI)", "feature": None, "free_note": "günde 30 mesaj", "paid_note": "günde 300 mesaj"},
        {"label": "Tavsiye editörü", "feature": None},
        {"label": "Shorts stüdyosu (AI kırpma)", "feature": SHORTS},
        {"label": "Animasyon stüdyosu", "feature": ANIMATION},
        {"label": "Öncelikli listeleme", "feature": PRIORITY_LISTING},
    ],
}


def catalog() -> dict[str, Any]:
    return {"plans": PLANS, "comparison": COMPARISON, "trial_days": TRIAL_DAYS, "free_plan": FREE_PLAN}
