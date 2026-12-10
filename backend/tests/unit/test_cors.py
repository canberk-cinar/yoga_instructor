import pytest
from httpx import ASGITransport, AsyncClient

from src.config import get_settings


@pytest.fixture
def app_with(monkeypatch):
    def build(origins):
        monkeypatch.setattr(get_settings(), "cors_origins", origins)
        from main import create_app

        return create_app()

    return build


async def _preflight(app, origin):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        return await c.options(
            "/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization",
            },
        )


async def test_listed_origin_gets_cors_headers(app_with):
    r = await _preflight(app_with(["http://localhost:5173"]), "http://localhost:5173")
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert r.headers["access-control-allow-credentials"] == "true"


async def test_other_origin_is_not_allowed(app_with):
    r = await _preflight(app_with(["http://localhost:5173"]), "https://evil.example")
    assert "access-control-allow-origin" not in r.headers


async def test_no_origins_means_no_cors(app_with):
    r = await _preflight(app_with([]), "http://localhost:5173")
    assert "access-control-allow-origin" not in r.headers


def test_wildcard_is_refused(app_with):
    with pytest.raises(ValueError):
        app_with(["*"])
