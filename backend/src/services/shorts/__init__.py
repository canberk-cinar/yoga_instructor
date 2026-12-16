"""Shorts studio (W9b): turn a trainer's lesson video into short vertical clips.

Everything here is pure or a thin ffmpeg wrapper; jobs live in db_services/shorts.py.
- `sniff_video`  container check by magic bytes (never trust the file name).
- `probe`        duration / size / audio via ffprobe.
- `signals`      per-second motion (frame difference) and loudness (RMS), streamed from ffmpeg pipes.
- `pick_highlights`  rule-based moments: busy and audible windows, non-overlapping, scored 0-100.
- `render_args`  the ffmpeg command for one clip: cut, centre crop to 9:16, 1080x1920, optional text.
- `sign` / `verify`  short-lived signed media links (a <video> tag cannot send an Authorization header).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

CLIP_MIN_S = 10
CLIP_MAX_S = 60
FPS = 2  # motion samples per second
THUMB_W, THUMB_H = 64, 36
AUDIO_RATE = 4000


def sniff_video(head: bytes) -> str | None:
    """'mp4' (also mov / m4v: ISO base media), 'webm' (Matroska) or None."""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "mp4"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    return None


@dataclass(frozen=True)
class Probe:
    duration: float
    width: int
    height: int
    has_audio: bool


def probe(path: Path, ffprobe: str = "ffprobe") -> Probe:
    """Raises ValueError when the file is not a playable video."""
    out = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, timeout=60, check=False,
    )  # fmt: skip
    if out.returncode != 0:
        raise ValueError("not a video")
    data = json.loads(out.stdout or b"{}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError("no video stream")
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("unknown duration")
    return Probe(
        duration=duration,
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        has_audio=any(s.get("codec_type") == "audio" for s in data.get("streams", [])),
    )


def _motion(path: Path, ffmpeg: str) -> list[float]:
    """Mean absolute grey-level difference between consecutive tiny frames, averaged per second (0-255)."""
    frame = THUMB_W * THUMB_H
    args = [ffmpeg, "-v", "error", "-i", str(path), "-an", "-vf",
            f"fps={FPS},scale={THUMB_W}:{THUMB_H},format=gray", "-f", "rawvideo", "-"]  # fmt: skip
    per_second: list[float] = []
    prev: bytes | None = None
    acc: list[float] = []
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        assert proc.stdout is not None
        while chunk := proc.stdout.read(frame):
            if len(chunk) < frame:
                break
            if prev is not None:
                acc.append(sum(abs(a - b) for a, b in zip(chunk, prev, strict=True)) / frame)
            prev = chunk
            if len(acc) == FPS:
                per_second.append(sum(acc) / FPS)
                acc = []
    if acc:
        per_second.append(sum(acc) / len(acc))
    return per_second


def _loudness(path: Path, ffmpeg: str) -> list[float]:
    """RMS of mono 16-bit audio per second (0-32767); empty without an audio track."""
    args = [ffmpeg, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(AUDIO_RATE), "-f", "s16le", "-"]
    second = AUDIO_RATE * 2
    out: list[float] = []
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        assert proc.stdout is not None
        while chunk := proc.stdout.read(second):
            n = len(chunk) // 2
            if n == 0:
                break
            samples = memoryview(chunk[: n * 2]).cast("h")
            out.append(math.sqrt(sum(s * s for s in samples) / n))
    return out


def signals(path: Path, ffmpeg: str = "ffmpeg") -> tuple[list[float], list[float]]:
    return _motion(path, ffmpeg), _loudness(path, ffmpeg)


@dataclass(frozen=True)
class Highlight:
    start: int
    end: int
    score: int
    reason: str  # energetic | explained | calm (UI text key)


def _norm(xs: list[float]) -> list[float]:
    if not xs:
        return []
    lo, hi = min(xs), max(xs)
    return [0.0 if hi - lo < 1e-9 else (x - lo) / (hi - lo) for x in xs]


def pick_highlights(motion: list[float], loud: list[float], *, n: int = 5, length: int = 30) -> list[Highlight]:
    """Best `length`-second windows by motion (60 %) + sound (40 %), non-overlapping, best first.
    Rule-based: busy, audible moments make good shorts; the trainer still decides."""
    seconds = max(len(motion), len(loud))
    if seconds < CLIP_MIN_S:
        return []
    length = max(CLIP_MIN_S, min(length, seconds))
    m = _norm(motion) + [0.0] * (seconds - len(motion))
    a = _norm(loud) + [0.0] * (seconds - len(loud))
    has_audio = any(a)
    per = [0.6 * mi + 0.4 * ai if has_audio else mi for mi, ai in zip(m, a, strict=True)]
    # sliding-window sums
    window = sum(per[:length])
    sums = [window]
    for i in range(length, seconds):
        window += per[i] - per[i - length]
        sums.append(window)
    order = sorted(range(len(sums)), key=lambda i: -sums[i])
    taken: list[Highlight] = []
    for i in order:
        if len(taken) == n:
            break
        if any(i < h.end and h.start < i + length for h in taken):
            continue
        mot = sum(m[i : i + length]) / length
        snd = sum(a[i : i + length]) / length
        score = round(100 * sums[i] / length)
        reason = "energetic" if mot >= 0.5 else "explained" if has_audio and snd >= 0.5 else "calm"
        taken.append(Highlight(start=i, end=i + length, score=max(1, min(100, score)), reason=reason))
    return sorted(taken, key=lambda h: -h.score)


def _escape_text(text: str) -> str:
    """drawtext text value, inside quotes: escape what the option parser reads. Used with expansion=none, so
    "%" and "%{...}" in a trainer's text are drawn as written."""
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")


def render_args(
    src: Path, dst: Path, *, start: float, end: float, hook: str = "", caption: str = "", style: str = "bold",
    audio: str = "original", font: Path | None = None, ffmpeg: str = "ffmpeg",
) -> list[str]:  # fmt: skip
    """Cut [start, end], centre-crop to 9:16, scale to 1080x1920, H.264 + AAC, web-friendly (faststart).
    Text is drawn only with a font file and style != 'none' (drawtext needs a font)."""
    if not (0 <= start < end) or end - start > CLIP_MAX_S + 0.01:
        raise ValueError("bad range")
    vf = ["crop='min(iw,ih*9/16)':'min(ih,iw*16/9)'", "scale=1080:1920", "setsar=1"]
    if font is not None and style != "none":
        box = ":box=1:boxcolor=black@0.45:boxborderw=24" if style == "bold" else ""
        size = 64 if style == "bold" else 52
        if hook:
            vf.append(f"drawtext=fontfile='{font}':expansion=none:text='{_escape_text(hook)}':fontcolor=white:fontsize={size}"
                      f"{box}:x=(w-text_w)/2:y=h*0.12:enable='lt(t,2.5)'")  # fmt: skip
        if caption:
            vf.append(f"drawtext=fontfile='{font}':expansion=none:text='{_escape_text(caption)}':fontcolor=white:fontsize={size - 12}"
                      f"{box}:x=(w-text_w)/2:y=h*0.78")  # fmt: skip
    args = [ffmpeg, "-v", "error", "-y", "-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(src),
            "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart"]  # fmt: skip
    args += ["-an"] if audio == "muted" else ["-c:a", "aac", "-b:a", "128k"]
    return [*args, str(dst)]


def render(args: list[str], timeout: float = 600) -> None:
    out = subprocess.run(args, capture_output=True, timeout=timeout, check=False)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.decode(errors="replace")[-400:])


def find_font(configured: str | None) -> Path | None:
    candidates = [configured] if configured else []
    candidates += ["/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]  # fmt: skip
    for c in candidates:
        if c and Path(c).is_file():
            return Path(c)
    return None


def available(ffmpeg: str = "ffmpeg") -> bool:
    return shutil.which(ffmpeg) is not None


# --- signed media links -----------------------------------------------------------------------


def sign(kind: str, ident: str, exp: int, secret: str) -> str:
    msg = f"{kind}:{ident}:{exp}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()[:32]


def verify(kind: str, ident: str, exp: int, sig: str, secret: str, now: int) -> bool:
    return exp >= now and hmac.compare_digest(sign(kind, ident, exp, secret), sig)
