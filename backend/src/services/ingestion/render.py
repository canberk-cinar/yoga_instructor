"""Render a page region to PNG with pypdfium2 (Apache-2.0/BSD).

Rendering the *page* region (instead of extracting the embedded JPEG) is what
keeps the vector labels and leader lines in the picture.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
from PIL import ImageDraw

from src.services.ingestion.geometry import BBox

RENDER_PAD_PT = 4.0  # breathing room so strokes at the edge are not clipped


@dataclass(frozen=True, slots=True)
class RenderedImage:
    png: bytes
    sha256: str
    width: int
    height: int
    dpi: int


def render_region(
    pdf: pdfium.PdfDocument,
    page_index: int,
    bbox: BBox,
    dpi: int,
    mask: list[BBox] | None = None,
) -> RenderedImage:
    """Render `bbox` of a page. `mask` boxes (page coordinates) are painted
    white afterwards: they hide neighbouring body text that falls inside the
    region because embedded JPEGs often carry wide white margins."""
    page = pdf[page_index]
    try:
        page_w, page_h = page.get_size()
        box = bbox.pad(RENDER_PAD_PT)
        # pdfium's crop is "how much to cut from each side" in PDF points:
        # (left, bottom, right, top). Our bbox uses a top-left origin.
        crop = (
            max(box.x0, 0.0),
            max(page_h - box.bottom, 0.0),
            max(page_w - box.x1, 0.0),
            max(box.top, 0.0),
        )
        bitmap = page.render(scale=dpi / 72, crop=crop)
        image = bitmap.to_pil()
        if mask:
            scale = dpi / 72
            left, top = crop[0], crop[3]  # region origin in page coordinates
            draw = ImageDraw.Draw(image)
            for m in mask:
                m = m.pad(1.0)
                draw.rectangle(
                    [
                        (m.x0 - left) * scale,
                        (m.top - top) * scale,
                        (m.x1 - left) * scale,
                        (m.bottom - top) * scale,
                    ],
                    fill="white",
                )
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        png = buf.getvalue()
        return RenderedImage(
            png=png,
            sha256=hashlib.sha256(png).hexdigest(),
            width=image.width,
            height=image.height,
            dpi=dpi,
        )
    finally:
        page.close()


def asset_relpath(sha256: str) -> Path:
    """Content-addressed path: assets/ab/abcdef....png (2-char fan-out keeps
    directories small)."""
    return Path("assets") / sha256[:2] / f"{sha256}.png"


def save_png(root: Path, image: RenderedImage) -> Path:
    """Write the PNG under `root` unless an identical file already exists.
    Returns the path relative to `root`."""
    rel = asset_relpath(image.sha256)
    target = root / rel
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(image.png)
        tmp.replace(target)  # atomic: no half-written files after a crash
    return rel
