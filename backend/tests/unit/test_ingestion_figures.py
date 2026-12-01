"""Figure detection on hand-built PageLayouts (no PDF needed).

Coordinates follow the real Vrksasana page where useful, so a failure points
at the same situation in the book.
"""

from src.services.ingestion.figures import (
    build_caption_blocks,
    detect_figures,
    leader_owners,
    merge_label_lines,
    reading_order,
)
from src.services.ingestion.geometry import BBox
from src.services.ingestion.layout import PageLayout, Segment, TextLine, TextRole

DARK = (0.153, 0.145, 0.145)
TEAL = (0.314, 0.522, 0.584)


def line(id_, text, x0, top, x1, role=TextRole.small_dark, size=9.0, color=DARK):
    return TextLine(id_, text, BBox(x0, top, x1, top + 9), "Syntax-Roman", size, color, role)


def seg(p0, p1):
    return Segment(p0, p1, BBox.around([p0, p1]))


def page(lines, images=(), segments=(), frames=()):
    return PageLayout(0, 504, 720, 46, list(lines), list(images), list(frames), list(segments))


# --- leader ownership & label merging ---------------------------------------


def test_leader_goes_to_the_closest_line_only():
    tibialis = line(1, "Tibialis", 184.5, 500.85, 210.1)
    anterior = line(2, "anterior", 184.5, 510.85, 214.5)
    # Real endpoint from the book: 3.9 pt from "Tibialis", 2.6 pt from "anterior"
    assert leader_owners([tibialis, anterior], [(214.0, 508.3)]) == {2}


def test_two_line_label_with_one_leader_is_merged():
    tibialis = line(1, "Tibialis", 184.5, 500.85, 210.1)
    anterior = line(2, "anterior", 184.5, 510.85, 214.5)
    groups = merge_label_lines([tibialis, anterior], [tibialis, anterior], [(214.0, 508.3)])
    assert [[ln.text for ln in g] for g in groups] == [["Tibialis", "anterior"]]


def test_adjacent_lines_with_their_own_leaders_stay_separate():
    upper = line(1, "Flexor digiti minimi", 100, 100, 180)
    lower = line(2, "Abductor hallucis", 100, 110, 170)
    points = [(182, 104), (172, 114)]
    groups = merge_label_lines([upper, lower], [upper, lower], points)
    assert len(groups) == 2


def test_reading_order_clusters_rows_before_sorting_by_x():
    a = line(1, "Changes in", 100, 100.4, 150)
    b = line(2, "(a)", 155, 100.0, 165)  # italic fragment, 0.4 pt higher
    c = line(3, "next row", 100, 111, 140)
    assert [ln.text for ln in reading_order([c, b, a])] == ["Changes in", "(a)", "next row"]


# --- caption blocks ---------------------------------------------------------


def test_numbered_caption_absorbs_dark_text_on_its_row_and_below():
    lines = [
        line(1, "Figure 1.2", 179, 535.5, 218, TextRole.caption, color=TEAL),
        line(2, "Solid and liquid nutrition", 227, 535.6, 400),
        line(3, "system and exit as waste.", 179, 546.6, 380),
    ]
    blocks = build_caption_blocks(page(lines), exclude=set())
    assert [[ln.id for ln in b] for b in blocks] == [[1, 2, 3]]


def test_unnumbered_caption_does_not_absorb_dark_labels():
    lines = [
        line(1, "Exhale.", 238, 565, 265, TextRole.caption, color=TEAL),
        line(2, "Psoas", 238, 575, 260),
    ]
    blocks = build_caption_blocks(page(lines), exclude=set())
    assert [[ln.id for ln in b] for b in blocks] == [[1]]


def test_side_by_side_numbered_captions_stay_separate():
    lines = [
        line(1, "Figure 2.2", 60, 500, 100, TextRole.caption, color=TEAL),
        line(2, "The entire spine", 105, 500, 200),
        line(3, "Figure 2.3", 215, 500, 255, TextRole.caption, color=TEAL),
        line(4, "The first emergence", 260, 500, 380),
    ]
    blocks = build_caption_blocks(page(lines), exclude=set())
    assert sorted([ln.id for ln in b] for b in blocks) == [[1, 2], [3, 4]]


# --- whole-page detection ---------------------------------------------------


def test_free_figure_collects_labels_leaders_and_caption():
    image = BBox(154, 128, 391, 585)
    lines = [
        line(1, "Tensor", 139, 329, 164),
        line(2, "fascia lata", 139, 339, 177),
        line(3, "Gracilis", 283, 412, 315),  # inside the image, no leader
        line(4, "Tree pose, front view.", 200, 590, 300, TextRole.caption, color=TEAL),
        line(5, "Body text far away", 60, 650, 400, TextRole.body, size=11.0),
    ]
    segments = [seg((180.5, 343.6), (204.8, 346.3))]  # leader from "fascia lata" into the image
    (fig,) = detect_figures(page(lines, images=[image], segments=segments))
    assert fig.kind == "free"
    assert fig.labels == ["Tensor fascia lata", "Gracilis"]
    assert fig.caption == "Tree pose, front view."
    assert fig.bbox.x0 == 139  # region grew to include the label left of the image
    assert 5 not in fig.label_line_ids + fig.caption_line_ids


def test_framed_figure_takes_everything_inside_the_frame():
    frame = BBox(61, 262, 444, 438)
    lines = [
        line(1, "Talus", 300, 300, 330),
        line(2, "Base of", 400, 310, 430),
        line(3, "tibia", 400, 320, 420),
        line(4, "Foot bones from below.", 70, 410, 300, TextRole.caption, color=TEAL),
        line(5, "Outside the frame", 70, 450, 200),
    ]
    images = [BBox(103, 270, 213, 405), BBox(279, 269, 403, 403)]
    (fig,) = detect_figures(page(lines, images=images, frames=[frame]))
    assert fig.kind == "framed"
    assert len(fig.image_bboxes) == 2
    assert fig.labels == ["Talus", "Base of tibia"]
    assert fig.caption == "Foot bones from below."
    assert 5 not in fig.label_line_ids


def test_tiny_images_are_ignored():
    fig_list = detect_figures(page([], images=[BBox(10, 10, 15, 15)]))
    assert fig_list == []
