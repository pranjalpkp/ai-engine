
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


def test_liveness_returns_alive():
    with TestClient(app) as client:
        response = client.get("/internal/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_readiness_returns_ready_when_database_is_available():
    with patch("app.api.routes.check_database_connection") as check_db:
        with TestClient(app) as client:
            response = client.get("/internal/v1/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    check_db.assert_called_once()


def test_readiness_returns_503_when_database_is_unavailable():
    from sqlalchemy.exc import OperationalError

    with patch(
        "app.api.routes.check_database_connection",
        side_effect=OperationalError("SELECT 1", {}, Exception("DB unavailable")),
    ):
        with TestClient(app) as client:
            response = client.get("/internal/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database connection failed"


def test_root_path_configured_for_swagger_and_openapi():
    assert app.root_path == "/ai-engine"

    with TestClient(app) as client:
        docs_response = client.get("/docs")
        redoc_response = client.get("/redoc")
        openapi_response = client.get("/openapi.json")

    assert docs_response.status_code == 200
    assert "/ai-engine/openapi.json" in docs_response.text
    assert "/ai-engine/docs/oauth2-redirect" in docs_response.text

    assert redoc_response.status_code == 200
    assert "/ai-engine/openapi.json" in redoc_response.text

    assert openapi_response.status_code == 200
    assert {"url": "/ai-engine"} in openapi_response.json().get("servers", [])


def test_settings_normalizes_root_path():
    from app.core.config import Settings

    assert Settings(root_path="/ai-engine/").root_path == "/ai-engine"
    assert Settings(root_path="ai-engine").root_path == "/ai-engine"
    assert Settings(root_path="/").root_path == ""
    assert Settings(root_path="").root_path == ""
