from datetime import UTC, date, datetime, timedelta

from src.services.booking import (
    can_book_at,
    ended,
    free_cancellation,
    is_offered,
    modes_for,
    open_slots,
    slot_start,
)
from src.services.osm import bbox_query, parse

NOW = datetime(2026, 12, 10, 6, 0, tzinfo=UTC)  # Thursday 09:00 in Istanbul


def test_slot_times_are_istanbul_wall_time():
    assert slot_start(date(2026, 12, 11), 18 * 60 + 30) == datetime(2026, 12, 11, 15, 30, tzinfo=UTC)


def test_open_slots_skip_short_notice_and_mark_taken():
    weekly = {(3, 10 * 60), (3, 19 * 60), (4, 9 * 60)}  # Thu 10:00 (too soon), Thu 19:00, Fri 09:00
    taken = {datetime(2026, 12, 11, 6, 0, tzinfo=UTC)}  # Fri 09:00 Istanbul
    slots = open_slots(weekly, date(2026, 12, 10), 2, taken, NOW)
    assert [(s.starts_at.hour, s.taken) for s in slots] == [(16, False), (6, True)]


def test_offered_and_bookable():
    weekly = {(4, 9 * 60)}
    fri = datetime(2026, 12, 11, 6, 0, tzinfo=UTC)
    assert is_offered(weekly, fri) and not is_offered(weekly, fri + timedelta(minutes=30))
    assert can_book_at(fri, NOW) and not can_book_at(NOW + timedelta(hours=1), NOW)
    assert not can_book_at(NOW + timedelta(days=60), NOW)


def test_modes_prices_cancel_and_end():
    assert modes_for("both", 650, None) == {"online": 650}
    assert modes_for("in_person", 650, 800) == {"in_person": 800}
    assert free_cancellation(NOW + timedelta(hours=25), NOW) and not free_cancellation(NOW + timedelta(hours=5), NOW)
    assert ended(NOW - timedelta(minutes=51), 50, NOW) and not ended(NOW - timedelta(minutes=10), 50, NOW)


def test_overpass_query_and_parse():
    q = bbox_query(40.98, 29.01, 41.0, 29.04)
    assert q.startswith("[out:json]") and "(40.98,29.01,41.0,29.04)" in q and q.endswith("out center tags;")
    payload = {
        "elements": [
            {"type": "node", "id": 1, "lat": 40.99, "lon": 29.02,
             "tags": {"leisure": "fitness_centre", "name": "Demir Salon", "addr:street": "Moda Cd.",
                      "addr:housenumber": "12", "addr:suburb": "Moda", "opening_hours": "Mo-Su 06:00-23:00",
                      "operator": "kept out"}},
            {"type": "way", "id": 2, "center": {"lat": 40.991, "lon": 29.03}, "tags": {"sport": "yoga;pilates", "name": "Nefes Stüdyo"}},
            {"type": "node", "id": 3, "lat": 40.0, "lon": 29.0, "tags": {"leisure": "fitness_centre"}},  # unnamed
            {"type": "node", "id": 1, "lat": 40.99, "lon": 29.02, "tags": {"name": "Demir Salon"}},  # duplicate
        ]
    }  # fmt: skip
    gyms = parse(payload, default_city="İstanbul")
    assert [(g.name, g.kind, g.city) for g in gyms] == [
        ("Demir Salon", "fitness_centre", "İstanbul"),
        ("Nefes Stüdyo", "yoga", "İstanbul"),
    ]
    assert gyms[0].address == "Moda Cd. 12, Moda" and gyms[0].tags == {"opening_hours": "Mo-Su 06:00-23:00"}
