import pytest

from src.services.glossary.bridge import QueryBridge, Term, normalize, token_matches, tokenize
from src.services.glossary.loader import SEED_PATH, load_yaml, terms_from_dict


def term(term_id, tr, en, sanskrit=None, category="asana", extra=()):
    aliases = [("tr", tr), *[("en", e) for e in en], *extra]
    if sanskrit:
        aliases.append(("sa", sanskrit))
    return Term(term_id, category, tr, tuple(en), sanskrit, tuple(aliases))


TREE = term("vrksasana", "Ağaç Duruşu", ["Tree Pose"], "Vrksasana", extra=[("tr", "ağaç pozu")])
DOWN_DOG = term("adho", "Aşağı Bakan Köpek Pozu", ["Downward-Facing Dog Pose"], "Adho Mukha Svanasana")
LEVEL = term("c_level", "seviye", ["classification and level"], category="concept")
EASY = term("sukhasana", "Kolay Oturuş", ["Easy Posture"], "Sukhasana")


def test_normalize_is_turkish_aware_and_folds_diacritics():
    assert normalize("AĞAÇ DURUŞU") == "agac durusu"
    assert normalize("İnek Iğdır") == "inek igdir"  # dotted/dotless I handled before lower()
    assert normalize("Trikoṇāsana") == "trikonasana"  # IAST diacritics
    assert tokenize("Vrksasana'da hangi?") == ["vrksasana", "da", "hangi"]


@pytest.mark.parametrize(
    ("alias", "query", "ok"),
    [
        ("durusu", "durusunda", True),  # suffix after dropping the final vowel
        ("pozu", "pozunda", True),
        ("kulak", "kulagi", True),  # k -> g softening
        ("agac", "agaci", True),
        ("kol", "kolay", False),  # short alias tokens must match exactly
        ("seviye", "seviyelerindekiler", False),  # suffix too long
    ],
)
def test_token_matching_rules(alias, query, ok):
    assert token_matches(alias, query) is ok


def test_expand_appends_sanskrit_and_english_in_query_order():
    bridge = QueryBridge([TREE, LEVEL])
    expanded, matches = bridge.expand("Ağaç duruşunda hangi seviyede?")
    assert [m.term.term_id for m in matches] == ["vrksasana", "c_level"]  # "seviyede" = seviye + suffix
    assert expanded == "Ağaç duruşunda hangi seviyede? (Vrksasana; Tree Pose; classification and level)"
    assert bridge.expand("Hangi poz?") == ("Hangi poz?", [])


def test_longest_alias_wins_and_no_false_positive_on_short_words():
    bridge = QueryBridge([DOWN_DOG, EASY])
    _, m = bridge.expand("aşağı bakan köpek pozunda nefes")
    assert [x.term.term_id for x in m] == ["adho"]
    assert bridge.expand("Kolay bir poz var mı?") == ("Kolay bir poz var mı?", [])


def test_categories_restrict_matching():
    asanas_only = QueryBridge([TREE, LEVEL], categories=frozenset({"asana"}))
    assert [m.term.term_id for m in asanas_only.match("ağaç pozu seviye")] == ["vrksasana"]


def test_loader_adds_pose_word_variants_and_validates():
    _, (t,) = terms_from_dict(
        {
            "version": 1,
            "terms": [{"id": "x", "category": "asana", "sanskrit": "X", "en": ["X Pose"], "tr": "Ağaç Duruşu"}],
        }
    )
    assert ("tr", "Ağaç pozu") in t.aliases and ("sa", "X") in t.aliases
    with pytest.raises(ValueError, match="duplicate"):
        terms_from_dict({"version": 1, "terms": [{"id": "a", "category": "asana", "tr": "a"}] * 2})
    with pytest.raises(ValueError, match="unknown category"):
        terms_from_dict({"version": 1, "terms": [{"id": "a", "category": "food", "tr": "a"}]})


def test_seed_file_is_valid_and_covers_every_pose():
    version, terms = load_yaml(SEED_PATH)
    asanas = {t.sanskrit for t in terms if t.category == "asana"}
    assert version == 1 and len(asanas) >= 65
    for name in ("Vrksasana", "Navasana", "Baddha Konasana", "Adho Mukha Svanasana", "Virabhadrasana I"):
        assert name in asanas
