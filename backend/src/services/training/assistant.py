"""The trainer's lesson assistant (W9a), rule-based until an LLM key exists: it analyses the
trainer's lessons for missing movement areas, suggests moves for them and drafts a lesson plan.
Pure: the route loads the lessons and hands them over."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Movement areas recognised in move names (Turkish and common English names; lower-case match).
AREAS: dict[str, tuple[str, list[str], list[tuple[str, str]]]] = {
    "hip": ("Kalça açma", ["pigeon", "kelebek", "kurbağa", "90/90", "kalça", "dragon", "lunge", "malasana", "çömelme"],
            [("Pigeon", "60 sn her yan"), ("90/90 geçişleri", "8 tekrar"), ("Kalça fleksör esnemesi", "45 sn her yan")]),
    "shoulder": ("Omuz mobilitesi", ["omuz", "thread the needle", "göğüs", "kapı esnemesi", "port de bras", "lat"],
                 [("Thread the needle", "6 tekrar her yan"), ("Duvar melekleri", "10 tekrar"), ("Göğüs kapı esnemesi", "30 sn")]),
    "spine": ("Omurga ve sırt", ["kedi-inek", "twist", "kobra", "sfenks", "köprü", "omurga", "bird-dog", "jefferson"],
              [("Kedi-inek", "8 tekrar"), ("Supine twist", "60 sn her yan"), ("Sfenks", "60 sn")]),
    "core": ("Gövde (core)", ["plank", "hollow", "boat", "dead bug", "hundred", "teaser", "russian twist", "core", "curl-up"],
             [("Dead bug", "3×8 her yan"), ("Side plank", "3×30 sn her yan"), ("Hollow tutuş", "3×20 sn")]),
    "legs": ("Bacak kuvveti", ["squat", "chair", "warrior", "lunge", "step", "wall sit", "duvar oturuşu", "deadlift", "rdl"],
             [("Goblet squat", "3×10"), ("Reverse lunge", "3×8 her yan"), ("Chair pose", "45 sn")]),
    "balance": ("Denge", ["ağaç", "tree", "warrior iii", "tek ayak", "denge", "crow", "half moon"],
                [("Ağaç duruşu", "30 sn her yan"), ("Warrior III", "30 sn her yan"), ("Tek ayak duruşu", "30 sn her yan")]),
    "breath": ("Nefes ve gevşeme", ["nefes", "şavasana", "meditasyon", "diyafram", "beden taraması"],
               [("Diyafram nefesi", "6 nefes"), ("Kutu nefesi", "3 dk"), ("Şavasana", "3 dk")]),
}  # fmt: skip


@dataclass(frozen=True)
class Reply:
    text: str
    intent: str
    coverage: dict[str, int] = field(default_factory=dict)  # area → share of lessons that touch it (%)
    suggestions: list[dict[str, str]] = field(default_factory=list)  # {area, name, dose}
    chips: list[str] = field(default_factory=list)


def area_of(move: str) -> str | None:
    low = move.lower()
    for key, (_, words, _) in AREAS.items():
        if any(w in low for w in words):
            return key
    return None


def coverage(lessons: list[list[str]]) -> dict[str, int]:
    """For each area: the percentage of lessons with at least one move in it."""
    if not lessons:
        return dict.fromkeys(AREAS, 0)
    out = {}
    for key in AREAS:
        hits = sum(1 for moves in lessons if any(area_of(m) == key for m in moves))
        out[key] = round(100 * hits / len(lessons))
    return out


def intent(message: str) -> str:
    low = message.lower()
    if re.search(r"analiz|eksik|neler var|incele", low):
        return "analyze"
    if re.search(r"ekle|öner|ne ekleyebilirim|hareket", low):
        return "suggest"
    if re.search(r"plan|ders yaz|yeni ders|hazırla|oluştur", low):
        return "plan"
    return "help"


CHIPS = ["Derslerimi analiz et", "Bana ne ekleyebilirim?", "Yeni ders planı yaz"]


def respond(message: str, lessons: list[list[str]], name: str) -> Reply:
    """`lessons`: the move names of each of the trainer's lessons (own lessons and taught plans)."""
    kind = intent(message)
    cov = coverage(lessons)
    gaps = sorted((k for k in AREAS if cov[k] < 34), key=lambda k: cov[k])
    if kind in ("analyze", "suggest") and not lessons:
        return Reply("Henüz kayıtlı dersin yok. Kütüphaneden bir dersi kendi dersine dönüştür ya da yeni ders planı iste.",
                     kind, cov, [], ["Yeni ders planı yaz"])  # fmt: skip
    if kind == "analyze":
        strong = [AREAS[k][0] for k in AREAS if cov[k] >= 67]
        weak = [AREAS[k][0] for k in gaps[:3]]
        text = f"{len(lessons)} dersine baktım. "
        text += f"Güçlü olduğun alanlar: {', '.join(strong)}. " if strong else ""
        text += f"Az yer verdiğin alanlar: {', '.join(weak)}." if weak else "Alanlar dengeli görünüyor."
        return Reply(text, kind, cov, [], ["Bana ne ekleyebilirim?", "Yeni ders planı yaz"])
    if kind == "suggest":
        picks = [
            {"area": AREAS[k][0], "name": n, "dose": d}
            for k in (gaps[:3] or list(AREAS)[:2])
            for n, d in AREAS[k][2][:2]
        ]
        return Reply("Az çalıştığın alanlar için şu hareketleri öneririm. Tek dokunuşla planına ekleyebilirsin.",
                     kind, cov, picks, ["Yeni ders planı yaz"])  # fmt: skip
    if kind == "plan":
        return Reply("Branşın ve seviyene göre bir ders planı taslağı hazırladım. İnceleyip kendi dersine kaydedebilirsin.",
                     kind, cov, [], ["Derslerimi analiz et"])  # fmt: skip
    return Reply(f"Merhaba {name}! Derslerini analiz edebilir, eksik alanlar için hareket önerebilir ya da yeni bir ders "
                 "planı yazabilirim.", kind, cov, [], CHIPS)  # fmt: skip
