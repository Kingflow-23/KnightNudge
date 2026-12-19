"""Test that the API serves frontend assets without caching them."""

from fastapi.testclient import TestClient

from src.api.routes import create_app
from src.config import Settings


def test_frontend_responses_are_not_cached(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "frontend-cache.sqlite3"))

    with TestClient(app) as client:
        for path in ("/", "/app.js", "/styles.css"):
            response = client.get(path)

            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
