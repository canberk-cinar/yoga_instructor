"""Weekly progress report from workout logs and planned sessions (pure)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from src.services.training.progression import estimated_1rm


@dataclass(frozen=True, slots=True)
class LogView:
    finished_on: date
    session_id: str | None
    volume_kg: float
    rpe: int | None


@dataclass(slots=True)
class Week:
    start: date
    done: int = 0
    planned: int = 0
    volume_kg: float = 0.0
    rpe_values: list[int] = field(default_factory=list)

    @property
    def avg_rpe(self) -> float | None:
        return round(sum(self.rpe_values) / len(self.rpe_values), 1) if self.rpe_values else None

    @property
    def adherence(self) -> int | None:
        return round(100 * min(self.done, self.planned) / self.planned) if self.planned else None


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def volume(sets: list[dict]) -> float:
    return round(sum(float(s.get("load_kg") or 0) * int(s.get("reps") or 0) for s in sets), 1)


def weeks(logs: list[LogView], planned_days: list[date], today: date, count: int) -> list[Week]:
    """`count` weeks ending with the current one, newest first. Done = logged workouts; planned =
    program sessions scheduled that week."""
    start = monday(today)
    out = [Week(start - timedelta(weeks=i)) for i in range(count)]
    index = {w.start: w for w in out}
    for log in logs:
        w = index.get(monday(log.finished_on))
        if w is not None:
            w.done += 1
            w.volume_kg = round(w.volume_kg + log.volume_kg, 1)
            if log.rpe is not None:
                w.rpe_values.append(log.rpe)
    for d in planned_days:
        w = index.get(monday(d))
        if w is not None:
            w.planned += 1
    return out


def comment(week: Week, previous: Week | None) -> tuple[str, str]:
    """(coach's comment, next week's goal), deterministic and in Turkish."""
    parts: list[str] = []
    if week.done == 0:
        return (
            "Bu hafta henüz antrenman kaydın yok. Kısa bir seans bile seriyi başlatır.",
            "Bu hafta en az 2 antrenman",
        )
    if week.planned:
        parts.append(f"{week.planned} planlı antrenmandan {min(week.done, week.planned)} tanesini yaptın.")
    else:
        parts.append(f"Bu hafta {week.done} antrenman yaptın.")
    if previous and previous.volume_kg and week.volume_kg:
        change = round(100 * (week.volume_kg - previous.volume_kg) / previous.volume_kg)
        parts.append(f"Toplam hacim geçen haftaya göre %{abs(change)} {'arttı' if change >= 0 else 'azaldı'}.")
    rpe = week.avg_rpe
    if rpe is not None:
        if rpe >= 8.5:
            parts.append("Zorluk ortalaman yüksek; toparlanmaya dikkat et.")
            goal = "Zorluk ortalamasını 7–8 aralığına çek"
        elif rpe < 6.5:
            parts.append("Antrenmanlar kolay geliyor; yükleri artırmaya hazırsın.")
            goal = "Ağırlıklı hareketlerde +2,5 kg"
        else:
            parts.append("Zorluk puanların hedef aralığında.")
            goal = "Aynı tempoyla devam, uyumu %80'in üstünde tut"
    else:
        goal = "Her antrenmandan sonra zorluk puanı ver"
    if week.adherence is not None and week.adherence < 80:
        goal = f"Haftada en az {max(2, week.planned - 1)} antrenman"
    return " ".join(parts), goal


@dataclass(frozen=True, slots=True)
class Record:
    exercise: str
    load_kg: float
    reps: int
    on: date
    e1rm: float
    previous_e1rm: float | None


def records(sets_by_day: list[tuple[datetime, list[dict]]]) -> list[Record]:
    """Best set (estimated 1RM) per exercise, with the best before it for the delta. Oldest first input."""
    best: dict[str, Record] = {}
    for finished, sets in sorted(sets_by_day, key=lambda x: x[0]):
        for s in sets:
            e1 = estimated_1rm(float(s.get("load_kg") or 0), int(s.get("reps") or 0))
            ex = s["exercise"]
            if e1 <= 0:
                continue
            cur = best.get(ex)
            if cur is None or e1 > cur.e1rm:
                best[ex] = Record(
                    ex, float(s["load_kg"]), int(s["reps"]), finished.date(), round(e1, 1), cur.e1rm if cur else None
                )
    return sorted(best.values(), key=lambda r: r.on, reverse=True)
