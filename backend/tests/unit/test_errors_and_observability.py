"""Uniform error bodies and request ids (src/routes/errors.py, src/observability.py)."""

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.observability import RequestContextMiddleware
from src.routes.errors import register_exception_handlers, status_for
from src.shared.errors import ConflictError, DomainError, NotFoundError, ServiceUnavailableError


def _app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret internal detail")

    @app.get("/missing")
    async def missing():
        raise NotFoundError("Thing 1 not found")

    return app


async def test_unexpected_error_is_a_generic_500_with_request_id():
    transport = ASGITransport(app=_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/boom", headers={"X-Request-ID": "rid-1"})
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error", "request_id": "rid-1"}
    assert "secret" not in r.text


async def test_domain_errors_map_to_status_and_carry_request_id_header():
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://t") as c:
        r = await c.get("/missing")
    assert r.status_code == 404 and r.json() == {"detail": "Thing 1 not found"}
    assert len(r.headers["X-Request-ID"]) == 32


def test_status_mapping_follows_the_class_hierarchy():
    class ThreadGone(NotFoundError):
        pass

    assert status_for(ThreadGone("x")) == 404
    assert status_for(ConflictError("x")) == 409
    assert status_for(ServiceUnavailableError("x")) == 503
    assert status_for(DomainError("x")) == 400
