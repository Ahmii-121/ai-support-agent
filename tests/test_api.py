"""API tests.

``test_health_shape``, ``test_metrics_endpoint`` and the auth-rejection test
need no services. The integration tests exercise the full HTTP stack against a
live, migrated + seeded Postgres and Redis and run only when RUN_INTEGRATION=1.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import integration


def _auth_headers(client: TestClient) -> dict[str, str]:
    """Mint a session token and return it as a bearer auth header."""
    resp = client.post("/auth/session")
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_health_shape():
    from app.main import app

    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body["checks"]) == {"database", "redis"}
    assert body["status"] in {"ok", "degraded"}


def test_metrics_endpoint():
    from app.main import app

    with TestClient(app) as client:
        resp = client.get("/metrics")
    assert resp.status_code == 200
    assert "http_requests_total" in resp.text


def test_chat_requires_auth():
    """With auth enabled (default), /chat rejects a missing bearer token
    before touching any datastore."""
    from app.main import app

    with TestClient(app) as client:
        resp = client.post("/chat", json={"message": "hello"})
    assert resp.status_code == 401


@integration
def test_chat_order_lookup_end_to_end():
    from app.main import app

    with TestClient(app) as client:
        headers = _auth_headers(client)
        resp = client.post(
            "/chat", json={"message": "status of order 1001?"}, headers=headers
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["channel"] == "web"
    assert "shipped" in body["reply"].lower()
    assert "lookup_order" in body["used_tools"]
    assert body["handoff"] is False


@integration
def test_chat_validation_error():
    from app.main import app

    with TestClient(app) as client:
        headers = _auth_headers(client)
        resp = client.post("/chat", json={"message": ""}, headers=headers)
    assert resp.status_code == 422


@integration
def test_admin_requires_token():
    from app.main import app

    with TestClient(app) as client:
        assert client.get("/admin/stats").status_code == 401
        ok = client.get("/admin/stats", headers={"X-Admin-Token": "test-token"})
        assert ok.status_code == 200
        assert "conversations" in ok.json()


@integration
def test_rate_limit_returns_429():
    from app.main import app

    # conftest sets the per-identity limit to 3/60s; one token = one identity.
    with TestClient(app) as client:
        headers = _auth_headers(client)
        codes = [
            client.post(
                "/chat", json={"message": "hello"}, headers=headers
            ).status_code
            for _ in range(5)
        ]
    assert 429 in codes
