async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_ready_reports_db_and_extensions(client):
    r = await client.get("/api/v1/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] is True
    assert body["extensions"]["pg_trgm"] is True
    assert body["extensions"]["unaccent"] is True
    assert body["migration_revision"] is not None


async def test_unknown_route_uses_error_contract(client):
    r = await client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "http_error"
