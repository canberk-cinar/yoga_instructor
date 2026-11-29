"""Builds a tiny, copyright-free PDF that mimics one page of the source book:

- a raster image (the "drawing"),
- 9 pt dark labels connected to the image by leader lines,
  including a two-line label ("Tibialis" / "anterior") with ONE leader,
- a 9 pt teal caption under the image,
- a 14 pt blue heading and 11 pt body text,
- a running head and a page number (page furniture).

Written by hand (no PDF library) so the exact drawing operators are visible.
PDF coordinates have their origin at the bottom-left; pdfplumber converts to
top-left (`top = 720 - y`).
"""

from __future__ import annotations

DARK = "0.153 0.145 0.145"
TEAL = "0.314 0.522 0.584"
BLUE = "0 0.357 0.42"


def _text(x: float, y: float, size: float, color: str, text: str) -> str:
    return f"{color} rg BT /F1 {size} Tf {x} {y} Td ({text}) Tj ET\n"


def _line(x0: float, y0: float, x1: float, y1: float) -> str:
    return f"{DARK} RG 0.75 w {x0} {y0} m {x1} {y1} l S\n"


def content_stream() -> str:
    s = ""
    s += _text(200, 690, 9, DARK, "YOGA ANATOMY")  # running head (top < 48)
    s += "q 200 0 0 300 150 300 cm /Im1 Do Q\n"  # image: x 150..350, top 120..420
    # Label 1, right of the image, leader from inside the image to the label
    s += _text(362, 497, 9, DARK, "Psoas major")
    s += _line(300, 500, 358, 500)
    # Label 2: two lines, one leader pointing between them (closer to "anterior")
    s += _text(80, 452, 9, DARK, "Tibialis")
    s += _text(80, 442, 9, DARK, "anterior")
    s += _line(200, 447, 116, 447)
    # Label 3: separate label 26 pt lower with its own leader (must NOT merge)
    s += _text(80, 416, 9, DARK, "Soleus")
    s += _line(200, 419, 110, 419)
    s += _text(150, 288, 9, TEAL, "A fixture caption under the drawing.")  # caption
    s += _text(60, 240, 14, BLUE, "Working")  # section heading
    s += _text(75, 220, 11, DARK, "Body text that must survive parsing.")
    s += _text(60, 25, 10, DARK, "46")  # page number: top = 720 - 25 - 10 = 685 (> 672), as in the book
    return s


def build_fixture_pdf() -> bytes:
    content = content_stream().encode("latin-1")
    # 2x2 RGB image, uncompressed: red, white / white, red
    pixels = bytes([200, 60, 50, 255, 255, 255, 255, 255, 255, 200, 60, 50])
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 504 720] "
        b"/Resources << /Font << /F1 4 0 R >> /XObject << /Im1 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB "
        b"/BitsPerComponent 8 /Length " + str(len(pixels)).encode() + b" >>\nstream\n"
        + pixels + b"\nendstream",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
