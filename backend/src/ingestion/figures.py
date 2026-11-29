"""Figure detection: which parts of a page belong to a figure, and which
small text lines are its labels or caption.

Why this is needed: in this book the anatomical drawings are raster JPEGs,
but the muscle names and the leader lines pointing at muscles are *vector*
objects drawn on top. Extracting the JPEG alone loses the labels, and plain
text extraction mixes the labels into the body text. So we rebuild each
figure from three ingredients:

    image bbox  ∪  leader segments touching it  ∪  label lines at their ends

Two figure kinds exist:
- framed: a teal rectangle containing one or more images, labels and a caption
- free:   an image with labels around it, optionally a teal caption below
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.ingestion.geometry import BBox, union_all
from src.ingestion.layout import PageLayout, Segment, TextLine, TextRole

IMAGE_TOUCH_PAD = 4.0  # a leader starts within this distance of its image
LABEL_TOUCH_PAD = 6.0  # a leader ends within this distance of its label
CONTINUATION_MAX_STEP = 12.0  # max top-to-top distance of two lines in one label
CAPTION_MAX_GAP = 30.0  # max distance between a free figure and its caption
NUMBERED_CAPTION_MAX_GAP = 80.0  # "Figure 1.2 ..." captions may sit beside the figure
FRAME_CONTAINS_PAD = 2.0
MIN_FIGURE_AREA = 400.0  # pt²; smaller images are decorative glyphs (bullets etc.)


_NUMBERED_CAPTION = re.compile(r"^Figure \d+\.\d+")


@dataclass(slots=True)
class Figure:
    page_index: int
    kind: str  # "framed" | "free"
    bbox: BBox  # region to render (image + leaders + labels [+ caption if framed])
    image_bboxes: list[BBox]
    labels: list[str] = field(default_factory=list)
    caption: str | None = None
    label_line_ids: list[int] = field(default_factory=list)
    caption_line_ids: list[int] = field(default_factory=list)


def _endpoints(seg: Segment) -> tuple[tuple[float, float], tuple[float, float]]:
    return seg.start, seg.end


def leader_owners(lines: list[TextLine], points: list[tuple[float, float]]) -> set[int]:
    """Ids of the lines that a leader points at.

    Each leader endpoint is given to the single closest line within
    LABEL_TOUCH_PAD. Nearest-only matters: an endpoint between "Tibialis" and
    "anterior" is close to both lines, but only one of them owns the leader,
    so the other one can still be merged into the same label.
    """
    owners: set[int] = set()
    for p in points:
        best: tuple[float, int] | None = None
        for ln in lines:
            d = ln.bbox.distance_to_point(p)
            if d <= LABEL_TOUCH_PAD and (best is None or d < best[0]):
                best = (d, ln.id)
        if best is not None:
            owners.add(best[1])
    return owners


def merge_label_lines(
    lines: list[TextLine],
    seeds: list[TextLine],
    leader_points: list[tuple[float, float]],
) -> list[list[TextLine]]:
    """Group label lines into multi-line labels.

    Rules (each leader line in the book points at exactly one label):
      1. Every seed line that owns a leader starts its own label.
      2. A line without a leader joins the label it is vertically adjacent to
         (top-to-top distance <= CONTINUATION_MAX_STEP, horizontal overlap);
         if several labels qualify, the closest one wins.
      3. Seed lines that joined nothing start their own label (labels drawn
         inside the image, or framed figures whose leaders were not detected),
         and can absorb adjacent leaderless lines in turn.
    So a label holds at most one leader-owning line: "Tibialis" / "anterior"
    (one leader) merge, "Vastus lateralis" / "Vastus medialis" (two leaders) don't.
    """
    owners = leader_owners(lines, leader_points)
    seed_ids = {ln.id for ln in seeds}
    groups: list[list[TextLine]] = [[ln] for ln in seeds if ln.id in owners]
    assigned = {ln.id for g in groups for ln in g}

    def attach_leaderless() -> None:
        changed = True
        while changed:
            changed = False
            for cand in lines:
                if cand.id in assigned or cand.id in owners:
                    continue
                best: tuple[float, list[TextLine]] | None = None
                for group in groups:
                    for member in group:
                        step = abs(cand.bbox.top - member.bbox.top)
                        if 0 < step <= CONTINUATION_MAX_STEP and cand.bbox.x_overlap(member.bbox) > 0:
                            if best is None or step < best[0]:
                                best = (step, group)
                if best is not None:
                    best[1].append(cand)
                    assigned.add(cand.id)
                    changed = True

    attach_leaderless()
    for ln in sorted(seeds, key=lambda ln: (ln.bbox.top, ln.bbox.x0)):
        if ln.id not in assigned and ln.id in seed_ids:
            groups.append([ln])
            assigned.add(ln.id)
            attach_leaderless()

    for group in groups:
        group[:] = reading_order(group)
    groups.sort(key=lambda g: (g[0].bbox.top, g[0].bbox.x0))
    return groups


def reading_order(lines: list[TextLine], row_tolerance: float = 3.0) -> list[TextLine]:
    """Sort lines top-to-bottom, then left-to-right within a row.

    Plain (top, x0) sorting breaks when one row contains fragments whose tops
    differ by a fraction of a point (an italic "(a)" inside a caption line):
    the fragment would jump ahead of the text to its left. Rows are therefore
    clustered first, using the tolerance.
    """
    rows: list[list[TextLine]] = []
    for ln in sorted(lines, key=lambda ln: ln.bbox.top):
        if rows and abs(ln.bbox.top - rows[-1][0].bbox.top) <= row_tolerance:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    return [ln for row in rows for ln in sorted(row, key=lambda ln: ln.bbox.x0)]


def _label_text(group: list[TextLine]) -> str:
    """Join lines into one string, re-joining words hyphenated at a line end
    ("agonist/antago-" + "nist" -> "agonist/antagonist")."""
    text = ""
    for ln in group:
        if text.endswith("-") and ln.text[:1].islower():
            text = text[:-1] + ln.text
        else:
            text = f"{text} {ln.text}" if text else ln.text
    return text


def build_caption_blocks(page: PageLayout, exclude: set[int]) -> list[list[TextLine]]:
    """Group caption lines into paragraphs.

    A block starts at a teal caption line and grows with
      - lines on the same row to its right (the intro chapters print a teal
        "Figure 1.2" followed by the caption text in dark grey), and
      - following lines (top-to-top <= CONTINUATION_MAX_STEP, horizontal overlap).
    Dark small lines may only join a block that starts with "Figure N.N";
    elsewhere dark 9 pt text next to a caption is a figure label.
    """
    small = [
        ln
        for ln in page.lines
        if ln.id not in exclude and ln.role in (TextRole.caption, TextRole.small_dark)
        and ln.size > 7.5  # 7 pt and smaller is footnote text / footnote markers
    ]
    used: set[int] = set()
    blocks: list[list[TextLine]] = []
    for start in sorted(small, key=lambda ln: (ln.bbox.top, ln.bbox.x0)):
        if start.id in used or start.role is not TextRole.caption:
            continue
        numbered = bool(_NUMBERED_CAPTION.match(start.text))
        block = [start]
        used.add(start.id)
        changed = True
        while changed:
            changed = False
            for ln in small:
                if ln.id in used or (ln.role is TextRole.small_dark and not numbered):
                    continue
                if _NUMBERED_CAPTION.match(ln.text):
                    continue  # "Figure N.N" always starts its own block
                # Same-row continuation only from the block's first row, so two
                # captions printed side by side in two columns stay separate.
                first_row = [m for m in block if abs(m.bbox.top - start.bbox.top) <= 3]
                same_row = any(
                    abs(ln.bbox.top - m.bbox.top) <= 3 and 0 <= ln.bbox.x0 - m.bbox.x1 <= 20
                    for m in first_row
                )
                next_row = any(
                    0 < ln.bbox.top - m.bbox.top <= CONTINUATION_MAX_STEP
                    and ln.bbox.x_overlap(m.bbox) > 0
                    for m in block
                )
                if same_row or next_row:
                    block.append(ln)
                    used.add(ln.id)
                    changed = True
        blocks.append(reading_order(block))
    return blocks


def _block_bbox(block: list[TextLine]) -> BBox:
    return union_all([ln.bbox for ln in block])


def _caption_block(lines: list[TextLine]) -> tuple[str, list[int]]:
    lines = reading_order(lines)
    return _label_text(lines), [ln.id for ln in lines]


def detect_figures(page: PageLayout) -> list[Figure]:
    """Find all figures on a page. Returned label/caption line ids must be
    removed from the body text by the caller."""
    images = [im for im in page.images if im.area >= MIN_FIGURE_AREA]
    small_dark = [ln for ln in page.lines if ln.role is TextRole.small_dark]
    captions = [ln for ln in page.lines if ln.role is TextRole.caption]
    figures: list[Figure] = []
    claimed_images: set[int] = set()
    claimed_lines: set[int] = set()

    # 1. Framed figures: everything inside a teal frame that holds an image.
    for frame in page.frames:
        inside = frame.pad(FRAME_CONTAINS_PAD)
        imgs = [i for i, im in enumerate(images) if inside.contains_point(im.center)]
        if not imgs:
            continue  # a sidebar box without a picture stays body text
        claimed_images.update(imgs)
        seg_points = [
            p for s in page.segments if inside.contains(s.bbox) for p in _endpoints(s)
        ]
        candidates = [ln for ln in small_dark if inside.contains(ln.bbox)]
        groups = merge_label_lines(candidates, candidates, seg_points)
        cap_lines = [ln for ln in captions if inside.contains(ln.bbox)]
        caption, cap_ids = _caption_block(cap_lines) if cap_lines else (None, [])
        fig = Figure(
            page_index=page.index,
            kind="framed",
            bbox=frame,
            image_bboxes=[images[i] for i in imgs],
            labels=[_label_text(g) for g in groups],
            caption=caption,
            label_line_ids=[ln.id for g in groups for ln in g],
            caption_line_ids=cap_ids,
        )
        claimed_lines.update(fig.label_line_ids, fig.caption_line_ids)
        figures.append(fig)

    # 2. Caption paragraphs outside frames. Built before labels so that dark
    #    caption text ("Figure 1.2  Solid and liquid ...") is never taken as a label.
    blocks = build_caption_blocks(page, exclude=claimed_lines)
    caption_ids = {ln.id for b in blocks for ln in b}

    # 3. Free figures: assign every leader segment to the image it starts from.
    free = [(i, im) for i, im in enumerate(images) if i not in claimed_images]
    leaders: dict[int, list[Segment]] = {i: [] for i, _ in free}
    for seg in page.segments:
        best: tuple[float, int] | None = None
        for i, im in free:
            d = min(im.distance_to_point(p) for p in _endpoints(seg))
            if d <= IMAGE_TOUCH_PAD and (best is None or d < best[0]):
                best = (d, i)
        if best is not None:
            leaders[best[1]].append(seg)

    free_figures: list[Figure] = []
    for i, im in free:
        segs = leaders[i]
        points = [p for s in segs for p in _endpoints(s)]
        pool = [ln for ln in small_dark if ln.id not in claimed_lines and ln.id not in caption_ids]
        owners = leader_owners(pool, points)
        seeds = [ln for ln in pool if im.contains_point(ln.bbox.center) or ln.id in owners]
        groups = merge_label_lines(pool, seeds, points)
        label_ids = [ln.id for g in groups for ln in g]
        parts = [im, *(s.bbox for s in segs), *(ln.bbox for g in groups for ln in g)]
        fig = Figure(
            page_index=page.index,
            kind="free",
            bbox=union_all(parts),
            image_bboxes=[im],
            labels=[_label_text(g) for g in groups],
            label_line_ids=label_ids,
        )
        claimed_lines.update(label_ids)
        free_figures.append(fig)

    # 4. Give each caption block to the nearest free figure: inside it, just
    #    below it, or (numbered captions only) beside it.
    for block in blocks:
        bbox = _block_bbox(block)
        numbered = bool(_NUMBERED_CAPTION.match(block[0].text))
        limit = NUMBERED_CAPTION_MAX_GAP if numbered else CAPTION_MAX_GAP
        best_fig: tuple[float, Figure] | None = None
        for fig in free_figures:
            if fig.caption is not None:
                continue
            d = fig.bbox.distance_to_box(bbox)
            below_or_inside = bbox.top >= fig.bbox.top and fig.bbox.x_overlap(bbox) > 0
            if d <= limit and (numbered or below_or_inside) and (best_fig is None or d < best_fig[0]):
                best_fig = (d, fig)
        if best_fig is not None:
            fig = best_fig[1]
            fig.caption, fig.caption_line_ids = _caption_block(block)
            claimed_lines.update(fig.caption_line_ids)

    figures.extend(free_figures)
    return figures
