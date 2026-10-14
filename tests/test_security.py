from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.security import require_service_token


app = FastAPI()


@app.get("/protected")
def protected_route(
    _: None = Depends(require_service_token),
):
    return {"message": "Access granted"}


client = TestClient(app)


def test_missing_token_returns_401():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token"
    )

    try:
        response = client.get("/protected")

        assert response.status_code == 401
        assert response.json()["detail"] == "Missing service token"
    finally:
        app.dependency_overrides.clear()


def test_invalid_token_returns_401():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token"
    )

    try:
        response = client.get(
            "/protected",
            headers={"Authorization": "Bearer wrong-token"},
        )

        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid service token"
    finally:
        app.dependency_overrides.clear()


def test_unconfigured_service_token_returns_503():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token=""
    )

    try:
        response = client.get("/protected")

        assert response.status_code == 503
        assert response.json()["detail"] == (
            "Service authentication is not configured"
        )
    finally:
        app.dependency_overrides.clear()


def test_valid_token_is_accepted():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token"
    )

    try:
        response = client.get(
            "/protected",
            headers={
                "Authorization": "Bearer test-secret-token"
            },
        )

        assert response.status_code == 200
        assert response.json() == {"message": "Access granted"}
    finally:
        app.dependency_overrides.clear()