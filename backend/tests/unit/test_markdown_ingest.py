"""Markdown chunker (pure): front matter, one chunk per section, stable ids; citation labels."""

import pytest

from src.agents.composer.nodes import render_answer
from src.services.ingestion.markdown import chunk_markdown, parse_markdown
from src.services.safety.output_guard import forbidden_kind

SAMPLE = """---
chapter: 7
title: "Yoga in Pregnancy"
pages: [15, 16]
language: en
collection: health_evidence
safety_critical: true
population: pregnancy
topics: [pregnancy]
---

# Yoga in Pregnancy

Talk with your health care provider first.

## Safety Modifications

- Hot yoga should be avoided.
- Prenatal classes are a good idea.

## Evidence

Yoga may help to reduce stress.
"""


def _chunks(tmp_path, text=SAMPLE):
    path = tmp_path / "07.md"
    path.write_text(text, encoding="utf-8")
    return chunk_markdown(parse_markdown(path, "health/07.md"), "nccih", "Yoga for Health")


def test_one_chunk_for_the_intro_and_one_per_section(tmp_path):
    drafts = _chunks(tmp_path)
    assert [d.section_path for d in drafts] == [
        ["Yoga for Health", "Yoga in Pregnancy"],
        ["Yoga for Health", "Yoga in Pregnancy", "Safety Modifications"],
        ["Yoga for Health", "Yoga in Pregnancy", "Evidence"],
    ]
    assert drafts[1].content == "- Hot yoga should be avoided.\n- Prenatal classes are a good idea."
    assert drafts[1].content_for_embedding.startswith("Yoga for Health > Yoga in Pregnancy > Safety Modifications: ")
    assert all(d.safety_critical and (d.page_start, d.page_end) == (15, 16) for d in drafts)
    assert drafts[0].metadata == {"chapter": 7, "topics": ["pregnancy"], "population": "pregnancy"}


def test_ids_are_stable_and_change_with_the_text(tmp_path):
    first = [d.chunk_id for d in _chunks(tmp_path)]
    assert [d.chunk_id for d in _chunks(tmp_path)] == first
    changed = [d.chunk_id for d in _chunks(tmp_path, SAMPLE.replace("reduce stress", "ease stress"))]
    assert changed[:2] == first[:2] and changed[2] != first[2]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("# No front matter\n", "front matter block"),
        (SAMPLE.replace('title: "Yoga in Pregnancy"\n', ""), "lacks title"),
        (SAMPLE.replace("pages: [15, 16]", "pages: 15"), "'pages' must be"),
        (SAMPLE.split("# Yoga")[0], "no text found"),
    ],
)
def test_bad_files_fail_with_a_clear_message(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        _chunks(tmp_path, text)


def test_citation_names_the_official_source_but_not_the_book():
    def item(cid, source_id, path):
        return {
            "chunk_id": cid,
            "source_id": source_id,
            "collection": "health_evidence",
            "section_path": path,
            "page_start": 15,
            "page_end": 16,
            "safety_critical": False,
        }

    draft = {"answerable": True, "claims": [{"text": "A.", "chunk_ids": ["a", "b"]}]}
    evidence = [
        item("a", "nccih-yoga-for-health", ["Yoga for Health", "Yoga in Pregnancy"]),
        item("b", "yoga-anatomy", ["Vrksasana", "Working"]),
    ]
    md, citations = render_answer(draft, evidence, "en")
    assert "[1] NIH / NCCIH › Yoga for Health › Yoga in Pregnancy" in md
    assert "[2] Vrksasana › Working" in md
    assert [c["source"] for c in citations] == ["NIH / NCCIH", None]


@pytest.mark.parametrize(
    "sentence",
    [
        "Yoga may help relieve low-back pain.",
        "The American College of Physicians suggests yoga as a first-line nondrug treatment of chronic low-back pain.",
        "Do not change conventional treatment without your provider.",
    ],
)
def test_output_guard_keeps_nccih_wording(sentence):
    assert forbidden_kind(sentence) is None
