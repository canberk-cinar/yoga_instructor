"""Shorts studio pure logic: container sniffing, highlight picking, render command, signed links."""

import subprocess
from pathlib import Path

import pytest

from src.services import shorts


def _has_drawtext() -> bool:
    if not shorts.available() or shorts.find_font(None) is None:
        return False
    filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, check=False)
    return b" drawtext " in filters.stdout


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
    assert "Dizin\\: ayak ucuna ’bak’" in joined and "text='100% nefes'" in joined
    assert joined.count("expansion=none") == 2
    plain = shorts.render_args(tmp_path / "in.mp4", tmp_path / "o.mp4", start=0, end=20, hook="x", font=None)
    assert "drawtext" not in " ".join(plain) and "aac" in plain
    with pytest.raises(ValueError):
        shorts.render_args(tmp_path / "in.mp4", tmp_path / "o.mp4", start=0, end=90)


@pytest.mark.skipif(not _has_drawtext(), reason="needs ffmpeg with drawtext and a DejaVu font")
@pytest.mark.parametrize("text", ["100% nefes", "%{pts}", "a\\b", "x\\:y", "Dizin: 'ayak', [a; b] = c"])
def test_text_is_drawn_exactly_as_typed_by_real_ffmpeg(tmp_path: Path, text: str):
    """The reference reads the text from a file, where no escaping exists; both must give the same pixels."""
    font = shorts.find_font(None)
    plain = tmp_path / "text.txt"
    plain.write_text(text.replace("'", "’"), encoding="utf-8")

    def frame(source: str) -> bytes:
        vf = f"drawtext=fontfile='{font}':expansion=none:{source}:fontcolor=white:fontsize=40:x=10:y=30"
        out = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=900x120:d=0.04",
                              "-vf", vf, "-frames:v", "1", "-f", "md5", "-"], capture_output=True, check=True)  # fmt: skip
        assert not out.stderr
        return out.stdout

    assert frame(f"text='{shorts._escape_text(text)}'") == frame(f"textfile='{plain}'")


def test_signed_links_expire_and_bind_kind_and_id():
    sig = shorts.sign("clip", "abc", 1000, "s" * 32)
    assert shorts.verify("clip", "abc", 1000, sig, "s" * 32, now=999)
    assert not shorts.verify("clip", "abc", 1000, sig, "s" * 32, now=1001)  # expired
    assert not shorts.verify("dl", "abc", 1000, sig, "s" * 32, now=999)  # a preview link is not a download link
    assert not shorts.verify("clip", "abd", 1000, sig, "s" * 32, now=999)
