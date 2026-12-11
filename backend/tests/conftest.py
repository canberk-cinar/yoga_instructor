"""Integration tests use the yoga_test database.
The schema is rebuilt at session start (alembic downgrade base → upgrade head)."""

import os
import tempfile
from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient

from src.config import BACKEND_DIR, get_settings


def _test_db_url() -> str:
    from dotenv import dotenv_values  # dependency of pydantic-settings

    url = os.environ.get("YOGA_TEST_DATABASE_URL") or dotenv_values(BACKEND_DIR / ".env").get("YOGA_TEST_DATABASE_URL")
    if not url:
        pytest.exit("YOGA_TEST_DATABASE_URL is not set (.env)", returncode=2)
    if url == get_settings().database_url:
        pytest.exit("Test database must differ from the development database", returncode=2)
    return url


@pytest.fixture(scope="session", autouse=True)
def test_database() -> str:
    url = _test_db_url()
    os.environ["YOGA_DATABASE_URL"] = url
    os.environ["YOGA_ENV"] = "test"
    os.environ["YOGA_MAIL_BACKEND"] = "memory"
    os.environ["YOGA_BACKGROUND_JOBS"] = "false"  # tests call housekeeping jobs directly
    os.environ["YOGA_PRIVATE_STORAGE_DIR"] = tempfile.mkdtemp(prefix="forma-private-")
    get_settings.cache_clear()

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"db_url={url}"]})()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return url


@pytest.fixture(scope="session")
async def client(test_database: str) -> AsyncIterator[AsyncClient]:
    from main import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c


@pytest.fixture(scope="session", autouse=True)
def _rate_limits_off(test_database):
    """Per-IP limits would trip across tests (one client IP); the rate-limit tests enable them."""
    settings = get_settings()
    settings.rate_limit_enabled = False
    yield
    settings.rate_limit_enabled = True


@pytest.fixture(scope="session")
async def admin(client: AsyncClient) -> dict[str, str]:
    """Bearer headers of an admin user (admins exist only via seed_admin.py / factories)."""
    from src.database.models import UserRole
    from tests.factories import make_user

    _, headers = await make_user(UserRole.admin)
    return headers


@pytest.fixture
async def member(client: AsyncClient) -> dict[str, str]:
    from tests.factories import make_user

    _, headers = await make_user()
    return headers
