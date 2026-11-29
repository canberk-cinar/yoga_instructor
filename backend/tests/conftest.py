"""Entegrasyon testleri yoga_test veritabanını kullanır.
Oturum başında şema sıfırdan migrate edilir (alembic downgrade base → upgrade head)."""

import os
from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient

from src.config import BACKEND_DIR, get_settings


def _test_db_url() -> str:
    from dotenv import dotenv_values  # pydantic-settings bağımlılığı

    url = os.environ.get("YOGA_TEST_DATABASE_URL") or dotenv_values(BACKEND_DIR / ".env").get(
        "YOGA_TEST_DATABASE_URL"
    )
    if not url:
        pytest.exit("YOGA_TEST_DATABASE_URL tanımlı değil (.env)", returncode=2)
    if url == get_settings().database_url:
        pytest.exit("Test DB'si geliştirme DB'siyle aynı olamaz", returncode=2)
    return url


@pytest.fixture(scope="session", autouse=True)
def test_database() -> str:
    url = _test_db_url()
    os.environ["YOGA_DATABASE_URL"] = url
    os.environ["YOGA_ENV"] = "test"
    get_settings.cache_clear()

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"db_url={url}"]})()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return url


@pytest.fixture(scope="session")
async def client(test_database: str) -> AsyncIterator[AsyncClient]:
    from src.app import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as c:
            yield c
