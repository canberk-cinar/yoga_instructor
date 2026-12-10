"""After-workout rules: personal records, next-load suggestion, the coach's feedback (deterministic).

Thresholds follow the design (WorkoutSummary): RPE 9-10 -> lighten 5 %; 7-8 -> same load, +1 rep;
1-6 -> +2.5 kg on loaded movements. DRAFT rules, to be reviewed by a qualified trainer.
"""

from __future__ import annotations

from dataclasses import dataclass


def estimated_1rm(load_kg: float, reps: int) -> float:
    """Epley estimate; 0 for unloaded sets."""
    if load_kg <= 0 or reps <= 0:
        return 0.0
    return load_kg * (1 + reps / 30)


def next_load(last_load: float | None, rpe: int | None) -> float | None:
    """Suggested load for the next time, rounded to 0.5 kg."""
    if last_load is None or last_load <= 0:
        return None
    if rpe is None or 7 <= rpe <= 8:
        nxt = last_load
    elif rpe >= 9:
        nxt = last_load * 0.95
    else:
        nxt = last_load + 2.5
    return round(nxt * 2) / 2


@dataclass(frozen=True, slots=True)
class Feedback:
    text: str
    adjustment: str


PAIN_TR = {"knee": "Diz", "back": "Bel", "shoulder": "Omuz", "neck": "Boyun"}


def feedback(rpe: int, mood: str | None, pain_areas: list[str]) -> Feedback:
    if rpe >= 9:
        text = (
            "Bugün limitine çok yakın çalıştın; bu sürdürülebilir değil. Bir sonraki antrenmanda yükü %5 azaltıyorum."
        )
        adj = "Ağırlıklar %5 düşer"
    elif rpe >= 7:
        text = "Tam hedeflenen zorlukta çalıştın. Tekrarların temizse aynı yükle bir tekrar ekleyeceğiz."
        adj = "Aynı yük, +1 tekrar"
    else:
        text = "Bu antrenman sana kolay geldi. Ağırlıklı hareketlerde 2,5 kg artırıyorum."
        adj = "Ağırlıklı hareketlerde +2,5 kg"
    if mood == "tired":
        text += " Yorgun hissettiğini not ettim; erken dinlen, yarın hafif bir gün yeterli."
    if pain_areas:
        names = " ve ".join(PAIN_TR.get(a, a) for a in pain_areas)
        text += f" {names} için programdan o bölgeyi yükleyen hareketleri çıkarıyorum."
    return Feedback(text, adj)
