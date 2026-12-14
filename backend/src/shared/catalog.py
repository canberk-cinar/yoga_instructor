"""Option lists shared by the onboarding, settings and later the program, marketplace and live-class
screens: one source for the backend validation and the clients (GET /api/v1/catalog).

Labels are Turkish (the product's language); slugs are stable identifiers stored in profiles.
Equipment and branch lists come from the Forma design canvas (EquipmentPicker, ExpertisePicker).
"""

from __future__ import annotations

from typing import Any, Final

GOALS: Final = {
    "muscle": {"tr": "Kas kazanmak", "hint": "Hipertrofi ve güç"},
    "fat": {"tr": "Yağ yakmak", "hint": "Kalori açığı, kondisyon"},
    "strength": {"tr": "Güçlenmek", "hint": "Daha ağır kaldırmak"},
    "mobility": {"tr": "Esnemek, rahat hareket", "hint": "Mobilite ve duruş"},
    "cardio": {"tr": "Kondisyon", "hint": "Nefes, dayanıklılık"},
    "health": {"tr": "Sağlıklı kalmak", "hint": "Genel form, enerji"},
}
MAX_GOALS: Final = 2

LEVELS: Final = {
    "new": {"tr": "Yeni başlıyorum", "hint": "Düzenli antrenmanım yok ya da uzun süredir ara verdim"},
    "mid": {"tr": "Orta seviye", "hint": "Haftada 2–3 kez antrenman yapıyorum"},
    "adv": {"tr": "İleri seviye", "hint": "Uzun süredir düzenli antrenman yapıyorum"},
}

PLACES: Final = {
    "home": {"tr": "Evde", "hint": "Ekipmanını bir sonraki adımda soracağım"},
    "gym": {"tr": "Salonda", "hint": "Yakınındaki salonları Keşfet'te göster"},
    "both": {"tr": "İkisinde de", "hint": "Ev ve salon için ayrı seçenekler"},
}

# Health data (KVKK special category): stored only with an active health_data consent and erased when
# that consent is withdrawn (db_services/profile.py).
PAIN_AREAS: Final = {"knee": {"tr": "Diz"}, "back": {"tr": "Bel"}, "shoulder": {"tr": "Omuz"}, "neck": {"tr": "Boyun"}}

DAYS_PER_WEEK: Final = (1, 7)
SESSION_MINUTES: Final = (15, 120)


# Which coach the onboarding suggests for a set of sports and goals (design: Onboarding).
def recommend_coach(sports: list[str], goals: list[str]) -> str:
    if {"yoga", "pilates"} & set(sports) or "mobility" in goals:
        return "lina"
    if "kondisyon" in sports or "cardio" in goals:
        return "tempo"
    if "fatloss" in sports or "fat" in goals:
        return "nova"
    return "atlas"


EQUIPMENT: Final[dict[str, dict[str, Any]]] = {
    "dumbbell": {
        "tr": "Dambıl",
        "hint": "Çift ya da ayarlanabilir",
        "details": ["Hafif 1–5 kg", "Orta 6–15 kg", "Ağır 16+ kg"],
    },
    "kettlebell": {"tr": "Kettlebell", "hint": "Swing ve goblet hareketleri", "details": ["Hafif", "Orta", "Ağır"]},
    "barbell": {"tr": "Halter bar + plaka", "hint": "Squat, deadlift, bench", "details": None},
    "bench": {"tr": "Bank", "hint": "Düz ya da ayarlanabilir", "details": ["Düz", "Ayarlanabilir"]},
    "rack": {"tr": "Squat rack / stand", "hint": "Güvenli ağır squat ve bench", "details": None},
    "band": {"tr": "Direnç bandı", "hint": "Uzun, kapalı halka", "details": ["Hafif", "Orta", "Ağır"]},
    "miniband": {"tr": "Mini bant", "hint": "Kalça ve bacak aktivasyonu", "details": None},
    "trx": {"tr": "Askı (TRX)", "hint": "Kapıya ya da bara takılır", "details": None},
    "pullup": {"tr": "Barfiks barı", "hint": "Kapı ya da duvar tipi", "details": None},
    "dip": {"tr": "Paralel bar", "hint": "Dips ve L-sit", "details": None},
    "pushgrip": {"tr": "Şınav tutacağı", "hint": "Bilek dostu şınav", "details": None},
    "abwheel": {"tr": "Karın tekerleği", "hint": "", "details": None},
    "rings": {"tr": "Jimnastik halkaları", "hint": "Tavana ya da bara asılır", "details": None},
    "parallettes": {"tr": "Paralet", "hint": "Düşük paralel barlar", "details": None},
    "mat": {"tr": "Yoga matı", "hint": "", "details": None},
    "blocks": {"tr": "Blok ve kayış", "hint": "Duruşlara destek", "details": None},
    "roller": {"tr": "Foam roller", "hint": "Kas gevşetme", "details": None},
    "bolster": {"tr": "Bolster / yoga yastığı", "hint": "Restoratif duruşlar", "details": None},
    "ywheel": {"tr": "Yoga tekerleği", "hint": "Omurga açma", "details": None},
    "yswing": {"tr": "Yoga askısı", "hint": "Havada yoga", "details": None},
    "pring": {"tr": "Pilates halkası", "hint": "", "details": None},
    "ball": {"tr": "Stabilite / pilates topu", "hint": "Denge ve core", "details": None},
    "reformer": {"tr": "Reformer", "hint": "Evde ya da stüdyoda", "details": None},
    "treadmill": {"tr": "Koşu bandı", "hint": "", "details": None},
    "bike": {"tr": "Kondisyon bisikleti", "hint": "", "details": None},
    "rower": {"tr": "Kürek makinesi", "hint": "", "details": None},
    "elliptical": {"tr": "Eliptik", "hint": "", "details": None},
    "rope": {"tr": "Atlama ipi", "hint": "Kısa ve yoğun kardiyo", "details": None},
    "step": {"tr": "Step platformu", "hint": "", "details": None},
    "box": {"tr": "Sandık (plyo box)", "hint": "", "details": None},
    "medball": {"tr": "Sağlık topu", "hint": "", "details": ["2–4 kg", "5–8 kg"]},
    "ladder": {"tr": "Çeviklik merdiveni", "hint": "Ayak hızı", "details": None},
    "hrm": {"tr": "Nabız saati ya da bandı", "hint": "Bölgeye göre antrenman", "details": None},
    "boxbag": {"tr": "Kum torbası", "hint": "Asılı ya da ayaklı", "details": None},
    "gloves": {"tr": "Boks eldiveni ve bandaj", "hint": "", "details": None},
    "pads": {"tr": "Fokus eldiveni", "hint": "Partnerle ya da koçla", "details": None},
    "scale": {"tr": "Akıllı tartı", "hint": "Yağ ve kas oranı takibi", "details": None},
}

SPORTS: Final[dict[str, dict[str, Any]]] = {
    "kuvvet": {
        "tr": "Kuvvet ve hipertrofi",
        "groups": [
            {"tr": "Ağırlıklar", "items": ["dumbbell", "kettlebell", "barbell", "bench", "rack"]},
            {"tr": "Direnç ve askı", "items": ["band", "miniband", "trx"]},
            {"tr": "Barfiks ve itiş", "items": ["pullup", "dip", "pushgrip"]},
            {"tr": "Yardımcı", "items": ["abwheel", "roller", "mat"]},
        ],
        "basic": ["dumbbell", "bench", "band", "mat"],
    },
    "yoga": {
        "tr": "Yoga ve mobilite",
        "groups": [
            {"tr": "Zemin", "items": ["mat", "blocks", "bolster"]},
            {"tr": "Destek", "items": ["ywheel", "yswing", "roller", "band"]},
            {"tr": "Denge", "items": ["ball"]},
        ],
        "basic": ["mat", "blocks"],
    },
    "pilates": {
        "tr": "Pilates",
        "groups": [
            {"tr": "Zemin", "items": ["mat", "pring", "ball"]},
            {"tr": "Direnç", "items": ["band", "miniband"]},
            {"tr": "Ekipman", "items": ["reformer", "roller"]},
        ],
        "basic": ["mat", "pring", "ball"],
    },
    "kondisyon": {
        "tr": "Koşu ve kondisyon",
        "groups": [
            {"tr": "Makineler", "items": ["treadmill", "bike", "rower", "elliptical"]},
            {"tr": "Hafif ekipman", "items": ["rope", "step", "box", "ladder"]},
            {"tr": "Takip", "items": ["hrm"]},
            {"tr": "Destek", "items": ["band", "kettlebell"]},
        ],
        "basic": ["rope", "hrm"],
    },
    "fatloss": {
        "tr": "Yağ yakımı",
        "groups": [
            {"tr": "Kardiyo", "items": ["rope", "treadmill", "bike", "rower", "step"]},
            {"tr": "Yük", "items": ["dumbbell", "kettlebell", "band", "medball"]},
            {"tr": "Takip", "items": ["hrm", "scale"]},
            {"tr": "Zemin", "items": ["mat"]},
        ],
        "basic": ["rope", "dumbbell", "mat"],
    },
    "calisthenics": {
        "tr": "Kalistenik",
        "groups": [
            {"tr": "Barlar ve halkalar", "items": ["pullup", "dip", "parallettes", "rings"]},
            {"tr": "Destek", "items": ["pushgrip", "band", "abwheel", "mat"]},
        ],
        "basic": ["pullup", "band", "mat"],
    },
    "boks": {
        "tr": "Boks ve dövüş",
        "groups": [
            {"tr": "Vuruş", "items": ["boxbag", "gloves", "pads"]},
            {"tr": "Kondisyon", "items": ["rope", "kettlebell", "band"]},
            {"tr": "Zemin", "items": ["mat"]},
        ],
        "basic": ["gloves", "rope", "mat"],
    },
}

BRANCH_CATEGORIES: Final = {
    "mind": "Beden & zihin",
    "str": "Kuvvet & kondisyon",
    "fight": "Dövüş sporları",
    "dance": "Dans & ritim",
    "out": "Açık hava & su",
    "health": "Sağlık & rehabilitasyon",
    "life": "Beslenme",
}

BRANCHES: Final[list[dict[str, Any]]] = [
    {
        "slug": "yoga",
        "category": "mind",
        "tr": "Yoga",
        "variants": [
            {"slug": "hatha", "tr": "Hatha"},
            {"slug": "vinyasa", "tr": "Vinyasa"},
            {"slug": "yin", "tr": "Yin"},
            {"slug": "guc", "tr": "Güç yogası"},
            {"slug": "ashtanga", "tr": "Ashtanga"},
            {"slug": "hyoga", "tr": "Hamile yogası"},
        ],
    },
    {
        "slug": "pilates",
        "category": "mind",
        "tr": "Pilates",
        "variants": [
            {"slug": "mat", "tr": "Mat pilates"},
            {"slug": "reformer", "tr": "Reformer"},
            {"slug": "hpilates", "tr": "Hamile pilatesi"},
        ],
    },
    {
        "slug": "meditasyon",
        "category": "mind",
        "tr": "Meditasyon & nefes",
        "variants": [
            {"slug": "nefes", "tr": "Nefes çalışması"},
            {"slug": "medit", "tr": "Rehberli meditasyon"},
            {"slug": "stres", "tr": "Stres yönetimi"},
        ],
    },
    {
        "slug": "mobilite",
        "category": "mind",
        "tr": "Mobilite & esneme",
        "variants": [
            {"slug": "omurga", "tr": "Omurga & omuz"},
            {"slug": "kalca", "tr": "Kalça & bacak"},
            {"slug": "esneme", "tr": "Tüm vücut esneme"},
        ],
    },
    {
        "slug": "kuvvet",
        "category": "str",
        "tr": "Kuvvet",
        "variants": [
            {"slug": "pl", "tr": "Powerlifting temelleri"},
            {"slug": "kb", "tr": "Kettlebell"},
            {"slug": "olimpik", "tr": "Olimpik kaldırış"},
            {"slug": "vucut", "tr": "Vücut geliştirme"},
        ],
    },
    {
        "slug": "calisthenics",
        "category": "str",
        "tr": "Calisthenics",
        "variants": [
            {"slug": "cbas", "tr": "Başlangıç"},
            {"slug": "barfiks", "tr": "Barfiks & dips"},
            {"slug": "statik", "tr": "Handstand & statik tutuşlar"},
        ],
    },
    {
        "slug": "fonksiyonel",
        "category": "str",
        "tr": "Fonksiyonel & CrossFit",
        "variants": [
            {"slug": "fonk", "tr": "Fonksiyonel antrenman"},
            {"slug": "wod", "tr": "CrossFit tarzı WOD"},
            {"slug": "sirkuit", "tr": "Sirkuit antrenmanı"},
        ],
    },
    {
        "slug": "kondisyon",
        "category": "str",
        "tr": "Kondisyon",
        "variants": [
            {"slug": "hiit", "tr": "HIIT"},
            {"slug": "tabata", "tr": "Tabata"},
            {"slug": "devre", "tr": "Devre antrenmanı"},
        ],
    },
    {
        "slug": "boks",
        "category": "fight",
        "tr": "Boks",
        "variants": [
            {"slug": "bteknik", "tr": "Boks tekniği"},
            {"slug": "boks", "tr": "Boks kondisyon"},
            {"slug": "spar", "tr": "Sparring"},
        ],
    },
    {
        "slug": "kickboks",
        "category": "fight",
        "tr": "Kickboks & Muay Thai",
        "variants": [{"slug": "kick", "tr": "Kickboks"}, {"slug": "muay", "tr": "Muay Thai"}],
    },
    {
        "slug": "yerdov",
        "category": "fight",
        "tr": "Yer dövüşü & savunma",
        "variants": [
            {"slug": "bjj", "tr": "Brazilian Jiu-Jitsu"},
            {"slug": "judo", "tr": "Judo"},
            {"slug": "savunma", "tr": "Kendini savunma"},
        ],
    },
    {
        "slug": "dans",
        "category": "dance",
        "tr": "Dans fitness",
        "variants": [
            {"slug": "zumba", "tr": "Zumba"},
            {"slug": "latin", "tr": "Latin dans"},
            {"slug": "hiphop", "tr": "Hip hop"},
            {"slug": "bale", "tr": "Bale fit"},
        ],
    },
    {
        "slug": "kosu",
        "category": "out",
        "tr": "Koşu",
        "variants": [
            {"slug": "k5", "tr": "İlk 5K"},
            {"slug": "k10", "tr": "10K hazırlık"},
            {"slug": "maraton", "tr": "Maraton"},
            {"slug": "patika", "tr": "Patika koşusu"},
        ],
    },
    {
        "slug": "bisiklet",
        "category": "out",
        "tr": "Bisiklet",
        "variants": [{"slug": "spin", "tr": "Spinning"}, {"slug": "yolbis", "tr": "Yol bisikleti"}],
    },
    {
        "slug": "yuzme",
        "category": "out",
        "tr": "Yüzme",
        "variants": [
            {"slug": "ybas", "tr": "Yetişkin başlangıç"},
            {"slug": "yteknik", "tr": "Teknik geliştirme"},
            {"slug": "ykond", "tr": "Yüzme kondisyon"},
        ],
    },
    {
        "slug": "tirmanis",
        "category": "out",
        "tr": "Tırmanış",
        "variants": [{"slug": "tduvar", "tr": "Duvar tırmanışı"}, {"slug": "bould", "tr": "Bouldering"}],
    },
    {
        "slug": "postur",
        "category": "health",
        "tr": "Postür & rehabilitasyon",
        "variants": [
            {"slug": "bel", "tr": "Bel & boyun"},
            {"slug": "dizkalca", "tr": "Diz & kalça"},
            {"slug": "sakat", "tr": "Sakatlık sonrası dönüş"},
        ],
    },
    {
        "slug": "hamile",
        "category": "health",
        "tr": "Hamile & doğum sonrası",
        "variants": [{"slug": "hamex", "tr": "Hamile egzersizi"}, {"slug": "dogum", "tr": "Doğum sonrası toparlanma"}],
    },
    {
        "slug": "ileriyas",
        "category": "health",
        "tr": "İleri yaş",
        "variants": [{"slug": "denge", "tr": "Denge & düşme önleme"}, {"slug": "hafifk", "tr": "Hafif kuvvet"}],
    },
    {
        "slug": "cocuk",
        "category": "health",
        "tr": "Çocuk & genç",
        "variants": [{"slug": "cjim", "tr": "Çocuk jimnastiği"}, {"slug": "gatlet", "tr": "Genç atletik gelişim"}],
    },
    {
        "slug": "beslenme",
        "category": "life",
        "tr": "Beslenme koçluğu",
        "variants": [
            {"slug": "kilo", "tr": "Kilo verme"},
            {"slug": "kas", "tr": "Kas kazanımı"},
            {"slug": "sporcu", "tr": "Sporcu beslenmesi"},
        ],
    },
]

NOTIFICATION_TOPICS: Final = {
    "coach": {"tr": "AI koç ve program", "hint": "Haftalık güncelleme, öneriler"},
    "book": {"tr": "Randevu ve ders", "hint": "Onay, hatırlatma, iptal"},
    "advice": {"tr": "Hoca tavsiyeleri", "hint": "Hocanın gönderdiği öneriler"},
    "remind": {"tr": "Hatırlatmalar", "hint": "Antrenman ve ders saati"},
    "pay": {"tr": "Ödeme ve abonelik", "hint": "Güvenlik ve fatura bildirimleri kapatılamaz"},
    "promo": {"tr": "Kampanya ve duyurular", "hint": "Yeni özellikler, indirimler"},
}
NOTIFICATION_CHANNELS: Final = ("push", "mail", "sms")
# Security and billing notices always go out (design: SettingsPanel).
LOCKED_NOTIFICATIONS: Final = frozenset({("pay", "push"), ("pay", "mail")})
DEFAULT_NOTIFICATIONS: Final = {
    f"{topic}|{channel}": (topic != "promo" and channel != "sms") or (topic, channel) in LOCKED_NOTIFICATIONS
    for topic in NOTIFICATION_TOPICS
    for channel in NOTIFICATION_CHANNELS
}

# Which switch of the settings screen governs each notification type; None = always sent (security).
PUSH_TOPIC: Final[dict[str, str | None]] = {
    "advice": "advice",
    "message": "advice",  # a trainer or student wrote
    "booking": "book",
    "wait": "book",
    "group": "book",
    "remind": "remind",
    "coach": "coach",
    "pay": "pay",
    "consent": None,
    "system": None,
}


def wants_push(switches: dict[str, bool], kind: str) -> bool:
    topic = PUSH_TOPIC.get(kind)
    if topic is None or (topic, "push") in LOCKED_NOTIFICATIONS:
        return True
    key = f"{topic}|push"
    return switches.get(key, DEFAULT_NOTIFICATIONS[key])


def catalog() -> dict[str, Any]:
    """Everything the clients render as choices, in one response."""
    return {
        "goals": GOALS,
        "max_goals": MAX_GOALS,
        "levels": LEVELS,
        "places": PLACES,
        "pain_areas": PAIN_AREAS,
        "days_per_week": DAYS_PER_WEEK,
        "session_minutes": SESSION_MINUTES,
        "sports": SPORTS,
        "equipment": EQUIPMENT,
        "branch_categories": BRANCH_CATEGORIES,
        "branches": BRANCHES,
        "notification_topics": NOTIFICATION_TOPICS,
        "notification_channels": NOTIFICATION_CHANNELS,
        "locked_notifications": sorted(f"{t}|{c}" for t, c in LOCKED_NOTIFICATIONS),
    }
