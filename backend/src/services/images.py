"""Uploaded photos: decode, check, re-encode. The output is a fresh JPEG built from pixels only, so
EXIF (GPS location, device, time) and any other embedded data never reach storage."""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from src.shared.errors import InvalidRequestError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000  # decompression-bomb guard (about 7000 x 5700)
MAX_SIDE = 2048


class InvalidImage(InvalidRequestError):
    pass


@dataclass(frozen=True, slots=True)
class CleanImage:
    data: bytes
    width: int
    height: int


def sanitize(raw: bytes) -> CleanImage:
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = probe.format
            w, h = probe.size
        if fmt not in ALLOWED_FORMATS:
            raise InvalidImage("Only JPEG, PNG or WebP photos are accepted")
        if w * h > MAX_PIXELS:
            raise InvalidImage("The photo is too large")
        with Image.open(io.BytesIO(raw)) as src:
            # Apply the camera's rotation, then keep only pixels: the EXIF tag itself is not copied.
            pixels: Image.Image = ImageOps.exif_transpose(src).convert("RGB")
        pixels.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        pixels.save(out, format="JPEG", quality=85, optimize=True)  # no exif / icc passed: none written
        return CleanImage(out.getvalue(), pixels.width, pixels.height)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise InvalidImage("The file is not a readable image") from exc
