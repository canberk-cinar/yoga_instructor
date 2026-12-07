"""Structural checks on eval/datasets/gold_v0.jsonl (no database needed)."""

from collections import Counter

import pytest

from scripts.eval_retrieval import GOLD_PATH, load_gold, normalize_path
from src.config import get_settings
from src.services.ingestion.markdown import chunk_markdown, discover_markdown, parse_markdown

TYPES = {"anatomy", "classification", "breathing", "safety", "etymology", "concept"}


@pytest.fixture(scope="module")
def gold():
    return load_gold()


def test_size_and_unique_ids(gold):
    assert 60 <= len(gold) <= 100
    ids = [g.id for g in gold]
    assert len(ids) == len(set(ids))


def test_language_mix_is_about_forty_percent_turkish(gold):
    tr = sum(g.lang == "tr" for g in gold) / len(gold)
    assert 0.35 <= tr <= 0.45
    assert {g.lang for g in gold} == {"en", "tr"}


def test_every_item_has_a_direct_answer_and_valid_fields(gold):
    for g in gold:
        assert g.type in TYPES, g.id
        assert g.query.strip(), g.id
        assert any(grade == 2 for _, grade in g.relevant), f"{g.id}: no grade-2 chunk"
        for path, grade in g.relevant:
            assert path and all(path), f"{g.id}: empty path part"
            assert grade in (1, 2), g.id
            assert path[-1].startswith("part ") is False, f"{g.id}: do not label 'part N'"


def test_no_duplicate_questions_and_all_types_covered(gold):
    queries = [g.query.lower() for g in gold]
    assert len(queries) == len(set(queries))
    assert set(Counter(g.type for g in gold)) == TYPES


def test_normalize_path_drops_only_a_trailing_part():
    assert normalize_path(["A", "B", "part 2"]) == ("A", "B")
    assert normalize_path(["A", "part 1", "B"]) == ("A", "part 1", "B")
    assert normalize_path(["A"]) == ("A",)


def test_health_gold_paths_exist_in_the_chunked_chapters():
    """Needs the local data/health folder (not committed); skipped without it."""
    folder = get_settings().data_dir / "health"
    files = discover_markdown(folder, get_settings().data_dir) if folder.is_dir() else []
    if not files:
        pytest.skip("data/health is not present")
    known = {
        normalize_path(d.section_path)
        for path, rel in files
        for d in chunk_markdown(parse_markdown(path, rel), "s", "Yoga for Health")
    }
    items = load_gold(GOLD_PATH.parent / "gold_health_v0.jsonl")
    assert len({i.id for i in items}) == len(items) >= 20
    for item in items:
        assert any(grade == 2 for _, grade in item.relevant), item.id
        assert [p for p, _ in item.relevant if p not in known] == [], item.id
