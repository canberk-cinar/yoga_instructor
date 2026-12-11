from src.services.training.assistant import coverage, intent, respond
from src.services.training.lesson_library import library
from src.shared.catalog import BRANCHES


def test_library_has_twelve_unique_lessons_per_branch_with_balanced_blocks():
    lib = library()
    assert len(lib) == 12 * len(BRANCHES) == 252
    assert len({d.key for d in lib}) == 252
    for d in lib:
        assert [b["name"] for b in d.blocks] == ["Isınma", "Ana bölüm", "Soğuma"]
        assert sum(b["minutes"] for b in d.blocks) == d.minutes and all(b["minutes"] > 0 for b in d.blocks)
        assert all(m["name"] and m["dose"] for b in d.blocks for m in b["moves"])
    assert library() == library()  # deterministic


def test_health_branches_carry_the_notice():
    lib = library()
    assert all(
        d.notice and "tıbbi tavsiye değildir" in d.blurb for d in lib if d.branch in ("postur", "hamile", "ileriyas")
    )
    assert not any(d.notice for d in lib if d.branch == "kuvvet")


def test_assistant_intents_and_gaps():
    assert intent("Derslerimi analiz et") == "analyze"
    assert intent("bana ne ekleyebilirim?") == "suggest"
    assert intent("yeni ders planı yaz") == "plan"
    lessons = [["Warrior II", "Plank", "Şavasana"], ["Squat", "Dead bug", "Kedi-inek"]]
    cov = coverage(lessons)
    assert cov["legs"] == 100 and cov["hip"] == 0
    r = respond("analiz", lessons, "Elif")
    assert "Kalça açma" in r.text
    s = respond("ne ekleyebilirim", lessons, "Elif")
    assert s.suggestions and {x["area"] for x in s.suggestions} >= {"Kalça açma"}
    assert respond("analiz", [], "Elif").text.startswith("Henüz kayıtlı dersin yok")
