import io
from datetime import date, datetime

import pytest
from PIL import Image

from src.services.images import InvalidImage, sanitize
from src.services.storage import LocalStorage
from src.services.training.report import LogView, comment, records, weeks


def _jpeg_with_gps(size=(400, 300), orientation=6) -> bytes:
    img = Image.new("RGB", size, (200, 80, 40))
    exif = Image.Exif()
    exif[0x0112] = orientation  # rotate 90°
    exif[0x8825] = {2: (41.0, 1.0, 0.0), 1: "N"}  # GPS IFD
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_sanitize_strips_metadata_and_applies_rotation():
    raw = _jpeg_with_gps()
    assert b"PhoneMaker" in raw
    clean = sanitize(raw)
    assert b"PhoneMaker" not in clean.data and b"Exif" not in clean.data
    with Image.open(io.BytesIO(clean.data)) as out:
        assert out.format == "JPEG" and not out.getexif()
        assert out.size == (300, 400) == (clean.width, clean.height)  # rotated by the orientation tag


def test_sanitize_downscales_and_rejects_non_images():
    buf = io.BytesIO()
    Image.new("RGB", (5000, 1000)).save(buf, format="PNG")
    assert max(sanitize(buf.getvalue()).width, 0) == 2048
    with pytest.raises(InvalidImage):
        sanitize(b"%PDF-1.7 not an image")
    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, format="GIF")
    with pytest.raises(InvalidImage):
        sanitize(gif.getvalue())


def test_local_storage_round_trip_and_containment(tmp_path):
    st = LocalStorage(tmp_path)
    st.put("photos/u1/a.jpg", b"x")
    assert st.get("photos/u1/a.jpg") == b"x"
    with pytest.raises(ValueError):
        st.put("../escape.jpg", b"x")
    st.delete_prefix("photos/u1")
    assert not (tmp_path / "photos" / "u1").exists()
    st.delete("photos/u1/a.jpg")  # missing: no error


def test_weekly_report_and_comment():
    today = date(2026, 12, 16)  # Wednesday
    logs = [
        LogView(date(2026, 12, 14), "a", 1000, 7),
        LogView(date(2026, 12, 15), "b", 1200, 8),
        LogView(date(2026, 12, 8), "c", 1000, 6),
    ]
    planned = [date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 17), date(2026, 12, 9), date(2026, 12, 10)]
    w = weeks(logs, planned, today, 3)
    assert [x.start for x in w] == [date(2026, 12, 14), date(2026, 12, 7), date(2026, 11, 30)]
    assert (w[0].done, w[0].planned, w[0].volume_kg, w[0].avg_rpe, w[0].adherence) == (2, 3, 2200, 7.5, 67)
    text, goal = comment(w[0], w[1])
    assert "%120 arttı" in text and "hedef aralığında" in text and goal == "Haftada en az 2 antrenman"
    assert comment(w[2], None)[0].startswith("Bu hafta henüz")


def test_records_keep_the_previous_best():
    rs = records(
        [
            (datetime(2026, 12, 1), [{"exercise": "goblet_squat", "reps": 10, "load_kg": 20}]),
            (
                datetime(2026, 12, 8),
                [{"exercise": "goblet_squat", "reps": 8, "load_kg": 24}, {"exercise": "plank", "seconds": 40}],
            ),
            (datetime(2026, 12, 9), [{"exercise": "goblet_squat", "reps": 5, "load_kg": 20}]),
        ]
    )
    assert len(rs) == 1 and rs[0].load_kg == 24 and rs[0].on == date(2026, 12, 8)
    assert rs[0].previous_e1rm == pytest.approx(26.7, abs=0.1)
