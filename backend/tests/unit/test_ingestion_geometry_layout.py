import pytest

from src.database.models.enums import PostureGroup
from src.services.ingestion.geometry import BBox, union_all
from src.services.ingestion.layout import TextRole, group_words_into_lines
from src.services.ingestion.manifest import describe

DARK = (0.153, 0.145, 0.145)


def word(text, x0, top, size=9.0, color=DARK, font="ABCDEF+Syntax-Roman"):
    width = len(text) * size * 0.5
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + width,
        "top": top,
        "bottom": top + size,
        "size": size,
        "fontname": font,
        "non_stroking_color": color,
    }


# --- geometry ---------------------------------------------------------------


def test_bbox_union_and_contains():
    a, b = BBox(0, 0, 10, 10), BBox(5, 5, 20, 30)
    assert a.union(b) == BBox(0, 0, 20, 30)
    assert union_all([a, b]).contains(a)
    assert not a.contains(b)


def test_bbox_distances():
    box = BBox(0, 0, 10, 10)
    assert box.distance_to_point((5, 5)) == 0
    assert box.distance_to_point((13, 14)) == pytest.approx(5.0)
    assert box.distance_to_box(BBox(13, 14, 20, 20)) == pytest.approx(5.0)
    assert box.distance_to_box(BBox(5, 5, 20, 20)) == 0


def test_bbox_intersects_is_strict():
    assert BBox(0, 0, 10, 10).intersects(BBox(9, 9, 12, 12))
    assert not BBox(0, 0, 10, 10).intersects(BBox(10, 0, 12, 10))  # touching edges only


# --- word grouping ----------------------------------------------------------


def test_words_on_one_baseline_join_into_a_line():
    lines = group_words_into_lines([word("Psoas", 100, 50), word("major", 125, 50)])
    assert [ln.text for ln in lines] == ["Psoas major"]
    assert lines[0].fontname == "Syntax-Roman"  # subset prefix stripped


def test_large_gap_splits_labels_on_the_same_height():
    lines = group_words_into_lines([word("Triceps", 40, 50), word("Psoas", 300, 50)])
    assert [ln.text for ln in lines] == ["Triceps", "Psoas"]


def test_different_size_or_colour_splits_lines():
    teal = (0.314, 0.522, 0.584)
    lines = group_words_into_lines([word("Label", 40, 50), word("caption", 66, 50, color=teal)])
    assert len(lines) == 2


# --- manifest ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("rel", "kind", "group", "page"),
    [
        ("1_Ayakta/046_Vrksasana_Tree_Pose.pdf", "pose", PostureGroup.standing, 46),
        ("6_Kol_Destekli/00_Bolum_Girisi.pdf", "chapter_intro", PostureGroup.arm_support, None),
        ("0_Giris/00_Giris_ve_Temel_Bolumler.pdf", "book_intro", None, None),
    ],
)
def test_describe_derives_metadata_from_path(tmp_path, rel, kind, group, page):
    path = tmp_path / rel
    src = describe(path, tmp_path)
    assert (src.kind, src.posture_group, src.book_page_hint) == (kind, group, page)
    assert src.rel_path == rel


def test_unknown_folder_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="Unknown folder"):
        describe(tmp_path / "9_Other/x.pdf", tmp_path)


def test_text_roles_enum_values_are_stable():
    # Values are written into the Phase 1 JSON output; renaming them breaks Phase 2.
    assert {r.value for r in TextRole} == {
        "body",
        "heading",
        "small_dark",
        "caption",
        "furniture",
    }
