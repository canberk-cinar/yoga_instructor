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


def _when(at: datetime) -> str:
    from zoneinfo import ZoneInfo

    return at.astimezone(ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")


def booking_requested(member: str, at: datetime, mode: str) -> dict[str, str]:
    kind = "online" if mode == "online" else "salonda"
    return {
        "type": "booking",
        "title": f"Yeni randevu talebi · {member}",
        "body": f"{_when(at)} · {kind}. Onaylamak ya da reddetmek için takvimine bak.",
        "link": "/trainer",
        "action": "Talebi aç",
    }


def booking_decided(trainer: str, at: datetime, accepted: bool) -> dict[str, str]:
    if accepted:
        return {"type": "booking", "title": "Randevun onaylandı", "body": f"{_when(at)} · {trainer}.",
                "link": "/bookings", "action": "Randevularım"}  # fmt: skip
    return {"type": "booking", "title": "Randevu talebin onaylanmadı",
            "body": f"{trainer}, {_when(at)} için talebini kabul edemedi. Başka bir saat seçebilirsin.",
            "link": "/bookings"}  # fmt: skip


def booking_canceled(by: str, at: datetime, for_trainer: bool) -> dict[str, str]:
    return {"type": "booking", "title": "Randevu iptal edildi", "body": f"{by}, {_when(at)} dersini iptal etti.",
            "link": "/trainer" if for_trainer else "/bookings"}  # fmt: skip


def booking_trainer_left(at: datetime) -> dict[str, str]:
    return {"type": "booking", "title": "Randevu iptal edildi",
            "body": f"Hoca hesabını kapattığı için {_when(at)} dersi iptal edildi. Ücret ödediysen tamamı iade edilir.",
            "link": "/bookings"}  # fmt: skip


def review_received(rating: int) -> dict[str, str]:
    return {"type": "booking", "title": f"Yeni değerlendirme · {rating}/5", "body": "Bir öğrencin dersini değerlendirdi.",
            "link": "/trainer/profile"}  # fmt: skip


def class_joined(title: str, at: datetime, waitlisted: bool) -> dict[str, str]:
    if waitlisted:
        return {"type": "wait", "title": f"Bekleme listesindesin · {title}",
                "body": f"{_when(at)}. Yer açılırsa otomatik olarak derse alınırsın.", "link": "/live"}  # fmt: skip
    return {"type": "group", "title": f"Derse kaydoldun · {title}", "body": f"{_when(at)}.", "link": "/live",
            "action": "Derslerim"}  # fmt: skip


def class_promoted(title: str, at: datetime) -> dict[str, str]:
    return {"type": "wait", "title": f"{title} dersinde yer açıldı", "body": f"{_when(at)}. Artık kayıtlısın.",
            "link": "/live", "action": "Derslerim"}  # fmt: skip


def class_canceled(title: str, at: datetime, minimum: bool) -> dict[str, str]:
    why = "Yeterli katılımcı olmadığı için" if minimum else "Hoca"
    return {"type": "group", "title": f"Ders iptal edildi · {title}",
            "body": f"{why} {_when(at)} dersi iptal edildi.", "link": "/live"}  # fmt: skip


def class_reminder(title: str, at: datetime) -> dict[str, str]:
    return {"type": "remind", "title": f"Hatırlatma · {title}", "body": f"{_when(at)}. Hocan seni bekliyor.",
            "link": "/live", "action": "Derslerim"}  # fmt: skip


def premium_ending(plan: str, until: datetime) -> dict[str, str]:
    return {"type": "pay", "title": f"{plan} süren yakında bitiyor",
            "body": f"Erişimin {until:%d.%m.%Y} tarihinde biter. Devam etmek için yeni dönem satın alabilirsin.",
            "link": "/premium", "action": "Aboneliği yönet"}  # fmt: skip


def booking_unpaid(at: datetime) -> dict[str, str]:
    return {"type": "booking", "title": "Ödenmeyen ders iptal edildi",
            "body": f"{_when(at)} dersi, ödeme ders saatinden 2 saat öncesine kadar yapılmadığı için iptal edildi.",
            "link": "/bookings"}  # fmt: skip


def seat_released(title: str, at: datetime) -> dict[str, str]:
    return {"type": "group", "title": f"Yerin bırakıldı · {title}",
            "body": f"{_when(at)} dersi için ödeme 2 saat öncesine kadar yapılmadığından yer başkasına açıldı.",
            "link": "/live"}  # fmt: skip


def message_push(conversation_id: object) -> dict[str, str]:
    """Push only (messages have their own unread list): no text and no name on the lock screen."""
    return {"title": "Yeni mesajın var", "body": "Okumak için Forma'yı aç.", "link": f"/messages/{conversation_id}"}
