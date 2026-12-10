"""Pure booking rules: open slots from weekly availability, lesson modes, cancellation timing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Istanbul")
LESSON_MINUTES = 50
MIN_LEAD = timedelta(hours=2)  # a request needs at least this much notice
HORIZON_DAYS = 28  # how far ahead members can book
FREE_CANCEL = timedelta(hours=24)


@dataclass(frozen=True)
class Slot:
    starts_at: datetime  # UTC
    taken: bool


def slot_start(day: date, minute_of_day: int) -> datetime:
    """Istanbul wall time → aware UTC datetime."""
    local = datetime.combine(day, time(minute_of_day // 60, minute_of_day % 60), tzinfo=TZ)
    return local.astimezone(UTC)


def open_slots(weekly: set[tuple[int, int]], start: date, days: int, taken: set[datetime], now: datetime) -> list[Slot]:
    """Every weekly start (weekday, minute) in [start, start+days) that is far enough ahead and inside
    the booking horizon, flagged when a live booking holds it."""
    out: list[Slot] = []
    last = (now.astimezone(TZ).date()) + timedelta(days=HORIZON_DAYS)
    for i in range(days):
        day = start + timedelta(days=i)
        if day > last:
            break
        for weekday, minute in sorted(weekly):
            if weekday != day.weekday():
                continue
            at = slot_start(day, minute)
            if at < now + MIN_LEAD:
                continue
            out.append(Slot(at, at in taken))
    return sorted(out, key=lambda s: s.starts_at)


def is_offered(weekly: set[tuple[int, int]], at: datetime) -> bool:
    local = at.astimezone(TZ)
    return (local.weekday(), local.hour * 60 + local.minute) in weekly and local.second == 0


def can_book_at(at: datetime, now: datetime) -> bool:
    return now + MIN_LEAD <= at <= now + timedelta(days=HORIZON_DAYS + 1)


def modes_for(place: str, price_online: int | None, price_in_person: int | None) -> dict[str, int]:
    """Lesson modes a trainer offers, with their prices."""
    out: dict[str, int] = {}
    if place in ("online", "both") and price_online is not None:
        out["online"] = price_online
    if place in ("in_person", "both") and price_in_person is not None:
        out["in_person"] = price_in_person
    return out


def free_cancellation(starts_at: datetime, now: datetime) -> bool:
    """Members cancel freely until 24 hours before; later cancellations are recorded as late."""
    return starts_at - now >= FREE_CANCEL


def ended(starts_at: datetime, minutes: int, now: datetime) -> bool:
    return starts_at + timedelta(minutes=minutes) <= now
