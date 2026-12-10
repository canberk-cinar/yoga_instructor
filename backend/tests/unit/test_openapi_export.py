from scripts.export_openapi import TARGET, render


def test_frontend_openapi_document_is_up_to_date():
    assert TARGET.exists(), "run: python -m scripts.export_openapi"
    assert TARGET.read_text(encoding="utf-8") == render(), "API changed: run python -m scripts.export_openapi"
