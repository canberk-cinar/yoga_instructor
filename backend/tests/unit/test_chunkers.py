"""Chunkers on hand-built ParsedDocuments (layout values copied from real pages)."""

from src.services.ingestion.chunkers.common import (
    MAX_TOKENS,
    PlacedLine,
    estimate_tokens,
    lines_to_paragraphs,
    make_chunk_id,
    split_text,
)
from src.services.ingestion.chunkers.pose import chunk_pose, link_pose_figures
from src.services.ingestion.chunkers.prose import chunk_prose
from src.services.ingestion.pipeline import (
    BodyLine,
    Box,
    ParsedDocument,
    ParsedFigure,
    ParsedPage,
    _fill_missing_book_pages,
)


def bl(text, x0=60.0, top=100.0, size=11.0, font="Syntax-Roman", bold=False, italic=False, role="body"):
    return BodyLine(
        text=text,
        bbox=Box(x0=x0, top=top, x1=x0 + 300, bottom=top + size),
        font=font,
        size=size,
        bold=bold,
        italic=italic,
        role=role,
    )


def heading(text, top):
    return bl(text, top=top, size=14.0, font="Syntax-Bold", bold=True, role="heading")


def doc(pages, kind="pose", figures=()):
    return ParsedDocument(
        rel_path="1_Ayakta/046_Test_Pose.pdf",
        kind=kind,
        posture_group="standing",
        content_sha256="0" * 64,
        page_count=len(pages),
        pages=[ParsedPage(index=i, book_page=46 + i, lines=lines) for i, lines in enumerate(pages)],
        figures=list(figures),
        warnings=[],
    )


def placed(lines):
    return [PlacedLine(ln, 0, 46) for ln in lines]


# --- paragraphs and splitting -----------------------------------------------


def test_first_line_indent_starts_a_paragraph():
    lines = placed(
        [
            bl("The adductors lengthen to get into position.", x0=60, top=100),
            bl("Abductors on the standing leg are working", x0=72, top=113),
            bl("eccentrically.", x0=60, top=126),
        ]
    )
    assert lines_to_paragraphs(lines) == [
        "The adductors lengthen to get into position.",
        "Abductors on the standing leg are working eccentrically.",
    ]


def test_hanging_indent_items_and_dehyphenation():
    lines = placed(
        [
            bl("Lifted leg: Iliacus and psoas major, glu-", x0=75, top=100),
            bl("teus maximus.", x0=90, top=113),
            bl("Standing leg: Piriformis.", x0=75, top=130),
        ]
    )
    assert lines_to_paragraphs(lines) == [
        "Lifted leg: Iliacus and psoas major, gluteus maximus.",
        "Standing leg: Piriformis.",
    ]


def test_indent_change_mid_sentence_does_not_split():
    # text wrapping around a figure shifts x, but the sentence goes on
    lines = placed(
        [
            bl("If the central tendon is stabilized and", x0=60, top=100),
            bl("the ribs are free to move", x0=72, top=113),
        ]
    )
    assert len(lines_to_paragraphs(lines)) == 1


def test_split_text_respects_max_and_overlaps():
    sentence = "The diaphragm moves the ribs and the abdominal wall together. "
    paragraphs = [sentence * 8 for _ in range(6)]  # ~6 x 90 tokens
    chunks = split_text(paragraphs)
    assert len(chunks) >= 2
    assert all(estimate_tokens(c) <= MAX_TOKENS for c in chunks)
    tail = chunks[0].split(". ")[-1]
    assert chunks[1].startswith(tail.strip()[:20])  # next chunk repeats the previous tail


def test_chunk_id_is_deterministic_and_content_sensitive():
    a = make_chunk_id("src", "f.pdf", ["Vrksasana", "Working"], "text")
    assert a == make_chunk_id("src", "f.pdf", ["Vrksasana", "Working"], "text")
    assert a != make_chunk_id("src", "f.pdf", ["Vrksasana", "Working"], "text changed")
    assert a != make_chunk_id("src", "f.pdf", ["Vrksasana", "Notes"], "text")


# --- pose chunker -----------------------------------------------------------


def pose_pages():
    page0 = [
        bl("Vrksasana", x0=210, top=60, size=18.0, font="ClearfaceGothicLH-Bold", bold=True),
        bl("Tree Pose", x0=225, top=81, size=12.0, font="Syntax-Bold", bold=True),
        bl("vrik-SHAHS-anna", x0=210, top=98),
        bl("vrksa = tree", x0=224, top=114, font="Syntax-Italic", italic=True),
        heading("Classification and Level", 579),
        bl("Basic asymmetrical standing balance", x0=75, top=600),
        heading("Cautions", 620),
        bl("People with inner ear disorders should practice near a wall.", top=641),
        bl("(continued)", x0=394, top=660, size=10.0, italic=True),
    ]
    page1 = [
        bl("(continued)", x0=113, top=60, size=10.0, italic=True),
        bl("Vrksasana", top=60, size=10.0),  # running head
        heading("Vrksasana Variation", 82),
        bl("Tree Pose With Arms Elevated", x0=59, top=111, size=12.0, font="Syntax-Bold", bold=True),
        bl("Working", top=571, font="Syntax-Bold", bold=True),
        bl("Infraspinatus, teres minor, deltoids.", x0=75, top=587),
        bl("Obstacles and Notes", top=608, font="Syntax-Bold", bold=True),
        bl("Overuse of the latissimus dorsi interferes.", top=624),
    ]
    return [page0, page1]


def figure(page_index, top):
    return ParsedFigure(
        page_index=page_index,
        book_page=46 + page_index,
        kind="free",
        bbox=Box(x0=100, top=top, x1=300, bottom=top + 200),
        image_count=1,
        labels=[],
        caption=None,
        asset_path="assets/aa/a.png",
        sha256="a" * 64,
        width=1,
        height=1,
        dpi=300,
    )


def test_pose_header_sections_and_variation():
    drafts, _ = chunk_pose(doc(pose_pages()), "src")
    by_path = {" > ".join(d.section_path): d for d in drafts}
    assert list(by_path) == [
        "Vrksasana",
        "Vrksasana > Classification and Level",
        "Vrksasana > Cautions",
        "Vrksasana > Tree Pose With Arms Elevated",
        "Vrksasana > Tree Pose With Arms Elevated > Working",
        "Vrksasana > Tree Pose With Arms Elevated > Obstacles and Notes",
    ]
    head = by_path["Vrksasana"]
    assert head.level == 0 and "Pronunciation: vrik-SHAHS-anna" in head.content
    assert "Etymology: vrksa = tree" in head.content

    variation = by_path["Vrksasana > Tree Pose With Arms Elevated"]
    assert variation.level == 0 and variation.parent_chunk_id == head.chunk_id
    working = by_path["Vrksasana > Tree Pose With Arms Elevated > Working"]
    assert working.parent_chunk_id == variation.chunk_id
    assert working.content_for_embedding.startswith("Vrksasana (Tree Pose) — Tree Pose With Arms Elevated — Working: ")


def test_running_heads_and_continued_markers_are_dropped():
    drafts, _ = chunk_pose(doc(pose_pages()), "src")
    text = " ".join(d.content for d in drafts)
    assert "(continued)" not in text
    cautions = next(d for d in drafts if d.section == "Cautions")
    assert cautions.content == "People with inner ear disorders should practice near a wall."


def test_safety_critical_sections():
    drafts, _ = chunk_pose(doc(pose_pages()), "src")
    flagged = {d.section for d in drafts if d.safety_critical}
    assert flagged == {"Cautions", "Obstacles and Notes"}


def test_figures_link_to_the_variant_they_follow():
    d = doc(pose_pages(), figures=[figure(0, 130), figure(1, 140)])
    drafts, _ = chunk_pose(d, "src")
    links = dict(link_pose_figures(d, drafts))
    main_paths = {" > ".join(drafts[i].section_path) for i in links[0]}
    var_paths = {" > ".join(drafts[i].section_path) for i in links[1]}
    assert main_paths == {"Vrksasana", "Vrksasana > Classification and Level", "Vrksasana > Cautions"}
    assert all("Tree Pose With Arms Elevated" in p for p in var_paths)


# --- prose chunker ----------------------------------------------------------


def test_prose_drop_cap_chapters_and_heading_reset():
    page0 = [
        bl("Dynamics of breathing", x0=84, top=53, size=20.0, font="ClearfaceGothicLH-Medium"),
        bl("T", x0=60, top=121, size=32.2, font="ClearfaceGothicLH-Bold", bold=True),
        bl("he most basic unit of life is the cell.", x0=77, top=126, size=10.0),
        bl("Prana and Apana", top=200, size=13.0, font="Syntax-Bold", bold=True, role="heading"),
        bl("Prana refers to what nourishes a living thing.", top=220, size=10.0),
    ]
    page1 = [
        bl("yoga and the spine", x0=84, top=53, size=20.0, font="ClearfaceGothicLH-Medium"),
        bl("The spine is a column.", top=126, size=10.0),
    ]
    drafts = chunk_prose(doc([page0, page1], kind="book_intro"), "src")
    paths = [d.section_path for d in drafts]
    assert paths == [
        ["Dynamics of breathing"],
        ["Dynamics of breathing", "Prana and Apana"],
        ["yoga and the spine"],  # new chapter: "Prana and Apana" must not leak in
    ]
    assert drafts[0].content == "The most basic unit of life is the cell."


def test_missing_page_numbers_are_inferred_from_neighbours():
    pages = [ParsedPage(index=i, book_page=None, lines=[]) for i in range(3)]
    pages[2].book_page = 3
    warnings: list[str] = []
    _fill_missing_book_pages(pages, warnings)
    assert [p.book_page for p in pages] == [1, 2, 3]
    assert warnings == ["2 page number(s) inferred from neighbouring pages"]
