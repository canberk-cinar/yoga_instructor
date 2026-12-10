"""Notification texts (Turkish, the product language). Never include health details: a notification may
be shown on a lock screen."""

from __future__ import annotations

from datetime import datetime


def trial_started(plan: str, until: datetime) -> dict[str, str]:
    return {
        "type": "pay",
        "title": f"{plan} denemen başladı",
        "body": f"{until:%d.%m.%Y} tarihine kadar tüm {plan} özellikleri açık. Ödeme bilgisi alınmadı.",
        "link": "/premium",
        "action": "Aboneliği yönet",
    }


def trial_ending(plan: str, until: datetime) -> dict[str, str]:
    return {
        "type": "pay",
        "title": f"{plan} denemen yakında bitiyor",
        "body": f"Erişimin {until:%d.%m.%Y} tarihinde biter; sonra Ücretsiz plana dönersin.",
        "link": "/premium",
        "action": "Aboneliği yönet",
    }


def program_ready(coach: str) -> dict[str, str]:
    return {
        "type": "coach",
        "title": f"{coach} programını yazdı",
        "body": "Bu ayın programı hazır. İlk antrenmanın Bugün ekranında.",
        "link": "/program",
        "action": "Programı aç",
    }


def trainer_approved() -> dict[str, str]:
    return {
        "type": "system",
        "title": "Hoca başvurun onaylandı",
        "body": "Profilini tamamlayıp yayınladığında öğrenciler seni görebilir.",
        "link": "/trainer/profile",
        "action": "Profilimi düzenle",
    }


def trainer_rejected(reason: str | None) -> dict[str, str]:
    body = "Başvurun şu an onaylanamadı."
    if reason:
        body += f" Not: {reason}"
    return {"type": "system", "title": "Hoca başvurun sonuçlandı", "body": body, "link": "/trainer"}
