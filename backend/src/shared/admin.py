"""Admin panel (W10): roles, permissions and their defaults. The super admin always has every
permission and cannot be edited; the other roles' grants live in `admin_role_perms`."""

from __future__ import annotations

from typing import Final

ROLES: Final[dict[str, dict[str, str]]] = {
    "super": {"name": "Süper yönetici", "desc": "Tüm yetkiler. Kilitli, değiştirilemez."},
    "support": {"name": "Destek", "desc": "Üyeleri görür ve gerektiğinde hesabı askıya alır."},
    "content": {"name": "İçerik moderatörü", "desc": "Hazır dersleri ve portfolyoları denetler."},
    "finance": {"name": "Plan ve finans", "desc": "Planları, özellik erişimini ve raporları yönetir."},
    "hr": {"name": "Hoca onayı", "desc": "Hoca başvurularını inceler ve onaylar."},
}
SUPER: Final = "super"

PERM_GROUPS: Final[list[tuple[str, list[tuple[str, str]]]]] = [
    ("Görüntüleme", [("overview", "Genel bakışı görme"), ("users_view", "Üyeleri ve hocaları görme"),
                     ("log_view", "Değişiklik kaydını görme"), ("export", "Raporları dışa aktarma")]),
    ("Özellikler", [("features_edit", "Plan özelliklerini düzenleme"), ("override", "Kullanıcıya özel erişim tanımlama")]),
    ("Hesaplar", [("plan_change", "Kullanıcı planını değiştirme"), ("suspend", "Hesabı askıya alma"),
                  ("trainer_approve", "Hoca başvurusunu onaylama")]),
    ("İçerik", [("library_manage", "Hazır AI derslerini yönetme"), ("portfolio_mod", "Portfolyoları denetleme")]),
    ("Güvenlik", [("admin_manage", "Yönetici ekleme ve rol atama")]),
]  # fmt: skip
PERMS: Final[frozenset[str]] = frozenset(p for _, group in PERM_GROUPS for p, _ in group)

DEFAULT_GRANTS: Final[dict[str, list[str]]] = {
    "support": ["overview", "users_view", "suspend"],
    "content": ["overview", "users_view", "library_manage", "portfolio_mod"],
    "finance": ["overview", "users_view", "log_view", "export", "features_edit", "override", "plan_change"],
    "hr": ["overview", "users_view", "trainer_approve", "portfolio_mod"],
}


def catalog() -> dict:
    return {
        "roles": [{"id": k, **v} for k, v in ROLES.items()],
        "groups": [{"name": n, "perms": [{"id": p, "name": label} for p, label in group]} for n, group in PERM_GROUPS],
    }
