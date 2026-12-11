"""Shorts studio pure logic: container sniffing, highlight picking, render command, signed links."""

from pathlib import Path

import pytest

from src.services import shorts


def test_sniff_video_by_magic_bytes():
    assert shorts.sniff_video(b"\x00\x00\x00\x20ftypisom\x00\x00") == "mp4"
    assert shorts.sniff_video(b"\x1a\x45\xdf\xa3rest-of-header") == "webm"
    assert shorts.sniff_video(b"<html><script>") is None
    assert shorts.sniff_video(b"") is None


def test_highlights_pick_busy_audible_windows_without_overlap():
    motion = [1.0] * 120
    loud = [100.0] * 120
    for i in range(30, 60):  # the energetic part
        motion[i] = 40.0
        loud[i] = 9000.0
    for i in range(90, 120):  # talking, little movement
        loud[i] = 8000.0
    picks = shorts.pick_highlights(motion, loud, n=3, length=30)
    assert picks[0].start == 30 and picks[0].end == 60 and picks[0].reason == "energetic"
    assert all(1 <= p.score <= 100 for p in picks)
    for a in picks:
        for b in picks:
            assert a is b or a.end <= b.start or b.end <= a.start
    assert any(p.start == 90 and p.reason == "explained" for p in picks)


def test_highlights_short_or_silent_videos():
    assert shorts.pick_highlights([1.0] * 5, []) == []
    silent = shorts.pick_highlights([float(i % 7) for i in range(40)], [], n=2, length=15)
    assert silent and all(p.end - p.start == 15 for p in silent)


def test_render_args_cut_crop_text_and_bounds(tmp_path: Path):
    font = tmp_path / "f.ttf"
    args = shorts.render_args(tmp_path / "in.mp4", tmp_path / "out.mp4", start=12, end=42, hook="Dizin: ayak ucuna 'bak'",
                              caption="100% nefes", style="bold", audio="muted", font=font)  # fmt: skip
    joined = " ".join(args)
    assert "-ss 12.00 -to 42.00" in joined and "scale=1080:1920" in joined and "-an" in args
    assert "Dizin\\: ayak ucuna ’bak’" in joined and "100\\% nefes" in joined
    plain = shorts.render_args(tmp_path / "in.mp4", tmp_path / "o.mp4", start=0, end=20, hook="x", font=None)
    assert "drawtext" not in " ".join(plain) and "aac" in plain
    with pytest.raises(ValueError):
        shorts.render_args(tmp_path / "in.mp4", tmp_path / "o.mp4", start=0, end=90)


def test_signed_links_expire_and_bind_kind_and_id():
    sig = shorts.sign("clip", "abc", 1000, "s" * 32)
    assert shorts.verify("clip", "abc", 1000, sig, "s" * 32, now=999)
    assert not shorts.verify("clip", "abc", 1000, sig, "s" * 32, now=1001)  # expired
    assert not shorts.verify("dl", "abc", 1000, sig, "s" * 32, now=999)  # a preview link is not a download link
    assert not shorts.verify("clip", "abd", 1000, sig, "s" * 32, now=999)
