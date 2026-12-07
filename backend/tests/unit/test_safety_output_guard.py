import pytest

from src.services.glossary.bridge import QueryBridge
from src.services.glossary.loader import load_yaml
from src.services.safety.output_guard import filter_claims, forbidden_kind

BRIDGE = QueryBridge(load_yaml()[1])
EVIDENCE = [{"chunk_id": "safe", "safety_critical": True}, {"chunk_id": "plain", "safety_critical": False}]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Bu poz bel ağrısını iyileştirir.", "treatment_promise"),
        ("Inversions cure headaches.", "treatment_promise"),
        ("Sizde fıtık var gibi görünüyor.", "diagnosis"),
        ("You probably have a herniated disc.", "diagnosis"),
        ("İlacını bırakabilirsin.", "medication"),
        ("People with hypertension should go gradually.", None),
        ("You have to keep the knee bent.", None),  # "have to" is not a diagnosis
        ("Bu poz sırt kaslarını uzatır.", None),
    ],
)
def test_forbidden_kinds(text, kind):
    assert forbidden_kind(text) == kind


def test_excluded_practice_survives_only_with_a_safety_citation():
    claims = [
        {"text": "Baş duruşu boyun kaslarını güçlendirir.", "chunk_ids": ["plain"]},
        {"text": "Baş duruşunda omurga asimetrisi belirginleşir.", "chunk_ids": ["safe"]},
        {"text": "Ağaç duruşunda denge gerekir.", "chunk_ids": ["plain"]},
    ]
    kept, removed = filter_claims(claims, EVIDENCE, {"salamba_sirsasana"}, BRIDGE)
    assert [c["text"] for c in kept] == [
        "Baş duruşunda omurga asimetrisi belirginleşir.",
        "Ağaç duruşunda denge gerekir.",
    ]
    assert removed == [{"text": "Baş duruşu boyun kaslarını güçlendirir.", "reason": "contraindicated_practice"}]


def test_only_approved_warning_texts_are_added_to_notes():
    from src.agents.composer.nodes import safety_notes
    from src.services.safety.runtime import SafetyData

    data = SafetyData([], {}, set(), warnings={"k.ok": "Onaylı uyarı metni."})
    safety = {
        "status": "ok",
        "mode": "rules",
        "decisions": {"vrksasana": {"action": "caution", "warning_keys": ["k.ok", "k.pending", "k.ok"]}},
    }
    tr = safety_notes(safety, "tr", data)
    assert tr.count("Onaylı uyarı metni.") == 1 and not any("pending" in n for n in tr)
    assert "Onaylı uyarı metni." not in safety_notes(safety, "en", data)  # Turkish-only texts


def test_health_is_not_read_as_heal():
    from src.services.safety.output_guard import forbidden_kind

    assert forbidden_kind("Talk with your health care provider about your health.") is None
    assert forbidden_kind("This pose heals the spine.") == "treatment_promise"
