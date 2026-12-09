from datetime import UTC, datetime

import pytest

from src.services.rate_limit import Limit, bucket_for


@pytest.mark.parametrize(
    ("spec", "expected"),
    [("5/minute", (5, 60)), ("30 / hour", (30, 3600)), ("2/seconds", (2, 1)), ("1/day", (1, 86400))],
)
def test_parse(spec, expected):
    limit = Limit.parse(spec)
    assert (limit.hits, limit.seconds) == expected


@pytest.mark.parametrize("spec", ["", "5", "5/week", "0/minute", "-1/minute", "five/minute"])
def test_parse_rejects(spec):
    with pytest.raises(ValueError):
        Limit.parse(spec)


def test_windows_align_and_retry_after():
    limit = Limit.parse("5/minute")
    now = datetime(2026, 12, 9, 10, 0, 45, 500000, tzinfo=UTC)
    assert limit.window_start(now) == datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC)
    assert limit.retry_after(now) == 15
    edge = datetime(2026, 12, 9, 10, 1, 0, tzinfo=UTC)
    assert limit.window_start(edge) == edge and limit.retry_after(edge) == 60


def test_bucket_hides_the_address():
    a = bucket_for("login", "203.0.113.7", "k" * 32)
    assert a == bucket_for("login", "203.0.113.7", "k" * 32)
    assert a != bucket_for("login", "203.0.113.8", "k" * 32)
    assert a != bucket_for("login", "203.0.113.7", "j" * 32)
    assert "203.0.113.7" not in a and len(a) <= 96
