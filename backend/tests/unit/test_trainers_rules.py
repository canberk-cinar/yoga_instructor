from src.services.trainers import document_extension, unknown_branches, valid_national_id


def test_national_id_checksum():
    assert valid_national_id("10000000146")  # a well-known valid test number
    assert not valid_national_id("10000000147")  # wrong last digit
    assert not valid_national_id("01234567890")  # leading zero
    assert not valid_national_id("1234567890")  # too short
    assert not valid_national_id("1000000014a")


def test_branches_must_come_from_the_catalog():
    assert unknown_branches(["yoga", "yoga:vinyasa"]) == []
    assert unknown_branches(["yoga:nope", "karate-kid"]) == ["yoga:nope", "karate-kid"]


def test_document_type_must_match_the_bytes():
    assert document_extension("application/pdf", b"%PDF-1.7 ...") == "pdf"
    assert document_extension("application/pdf", b"\x89PNG\r\n\x1a\n...") is None  # lies about its type
    assert document_extension("text/html", b"<html>") is None
