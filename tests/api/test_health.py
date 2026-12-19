"""Test application health checks."""

from fastapi.testclient import TestClient

from src.api.routes import create_app
from src.config import Settings


def test_health_reports_database_readiness(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "health.sqlite3"))

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok"}}


def test_health_returns_service_unavailable_when_database_cannot_be_opened(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "health.sqlite3"))
    app.state.services.database.path = str(
        tmp_path / "missing-directory" / "health.sqlite3"
    )

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "checks": {"database": "error"}}
