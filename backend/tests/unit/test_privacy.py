import pytest

from src.services.privacy.conditions import ConditionCoder, load_seed
from src.services.privacy.egress import is_tc_kimlik, mask_pii, prepare_outbound

VERSION, CONDITIONS = load_seed()
CODER = ConditionCoder(CONDITIONS)


def test_seed_is_consistent():
    codes = [c.code for c in CONDITIONS]
    assert len(codes) == len(set(codes)) and VERSION >= 1
    assert {"recent_surgery", "acute_severe_pain", "numbness_weakness"} <= {c.code for c in CONDITIONS if c.is_red_flag}


def test_coder_finds_suffixed_forms_and_replaces_whole_words():
    text = "Benim bel fıtığım var, kobra pozunu yapabilir miyim?"
    hits = CODER.find(text)
    assert [h.code for h in hits] == ["lumbar_disc_herniation"] and hits[0].surface == "bel fıtığım"
    assert CODER.replace(text, hits) == "Benim [lumbar disc herniation] var, kobra pozunu yapabilir miyim?"


def test_longest_alias_wins():
    assert [h.code for h in CODER.find("boyun fıtığım var")] == ["cervical_disc_herniation"]


@pytest.mark.parametrize(
    ("text", "masked", "kinds"),
    [
        ("Mailim ali.veli@example.com", "Mailim [email]", ["email"]),
        ("Tel: 0532 123 45 67", "Tel: [phone]", ["phone"]),
        ("+90 532 123 4567 ara", "[phone] ara", ["phone"]),
        ("TC 10000000146", "TC [national_id]", ["national_id"]),
        ("Sipariş 12345678901", "Sipariş 12345678901", []),  # 11 digits, invalid checksum: not an id
        ("IBAN TR33 0006 1005 1978 6457 8413 26", "IBAN [iban]", ["iban"]),
    ],
)
def test_pii_masking(text, masked, kinds):
    assert mask_pii(text) == (masked, kinds)


def test_tc_kimlik_checksum():
    assert is_tc_kimlik("10000000146") and not is_tc_kimlik("10000000147") and not is_tc_kimlik("01234567890")


@pytest.mark.parametrize(
    ("text", "consent", "blocked", "sent"),
    [
        ("Tansiyonum yüksek, baş duruşu yapabilir miyim?", False, "consent_required", ""),
        (
            "Tansiyonum yüksek, baş duruşu yapabilir miyim?",
            True,
            None,
            "[high blood pressure (hypertension)], baş duruşu yapabilir miyim?",
        ),
        ("Tansiyonum yüksek, doktorum yoga önerdi", True, "uncoded_health", ""),  # doctor: never sent
        ("Belim ağrıyor ve ilaç kullanıyorum, öne eğilebilir miyim?", True, "uncoded_health", ""),
        (
            "Ters duruşlar yüksek tansiyonda neden önerilmez?",
            False,
            None,
            "Ters duruşlar yüksek tansiyonda neden önerilmez?",
        ),  # general question: no personal data
        (
            "Astım hastaları hangi nefes tekniklerinden kaçınmalı?",
            False,
            None,
            "Astım hastaları hangi nefes tekniklerinden kaçınmalı?",
        ),  # "astım" ends in -m but is not 1st person
        ("Astımım var, ujjayi yapabilir miyim?", False, "consent_required", ""),
    ],
)
def test_prepare_outbound(text, consent, blocked, sent):
    out = prepare_outbound(text, CODER, consent)
    assert (out.blocked, out.text) == (blocked, sent)


def test_red_flags_are_reported_even_without_consent():
    out = prepare_outbound("Dizimden ameliyat oldum, lotus yapabilir miyim?", CODER, False)
    assert out.blocked == "consent_required" and out.red_flags == ["recent_surgery"]


def test_without_coder_personal_health_never_leaves():
    out = prepare_outbound("Hamileyim, hangi pozlar uygun?", None, True)
    assert out.blocked == "uncoded_health" and out.text == ""
