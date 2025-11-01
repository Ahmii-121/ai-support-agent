"""API tests.

``test_health_shape`` needs no services. The integration tests exercise the
full HTTP stack against a live, migrated + seeded Postgres and Redis and run
only when RUN_INTEGRATION=1.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import integration


def test_health_shape():
    from app.main import app

    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body["checks"]) == {"database", "redis"}
    assert body["status"] in {"ok", "degraded"}


@integration
def test_chat_order_lookup_end_to_end():
    from app.main import app

    with TestClient(app) as client:
        resp = client.post(
            "/chat", json={"user_id": "it-order", "message": "status of order 1001?"}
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
        resp = client.post("/chat", json={"user_id": "", "message": "hi"})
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

    # conftest sets the limit to 3/60s.
    with TestClient(app) as client:
        codes = [
            client.post("/chat", json={"user_id": "it-rl", "message": "hello"}).status_code
            for _ in range(5)
        ]
    assert 429 in codes
