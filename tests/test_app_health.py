from fastapi.testclient import TestClient
from app.main import app


def test_health_endpoint_is_database_independent():
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_fails_cleanly_without_database_configuration(monkeypatch):
    from app.core import db

    monkeypatch.delenv("DB_HOST", raising=False)
    db._pool = None
    response = TestClient(app).get("/readyz")
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"
