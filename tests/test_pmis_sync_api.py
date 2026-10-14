
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.security import require_service_token
from app.db.session import get_db, get_session_factory
def override_get_db():
    with get_session_factory()() as session:
        yield session
from app.main import app
from app.clients.pmis_client import PMISClientError
from unittest.mock import patch

from app.db.session import get_session_factory
from app.models import CandidateProfile

def test_candidate_sync_rejects_missing_token():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token",
        pmis_base_url="http://pmis.test",
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/sync/candidate/123"
            )

        assert response.status_code == 401
        assert response.json()["detail"] == "Missing service token"
    finally:
        app.dependency_overrides.clear()


def test_internship_sync_rejects_invalid_token():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token",
        pmis_base_url="http://pmis.test",
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/sync/internships",
                headers={"Authorization": "Bearer wrong-token"},
            )

        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid service token"
    finally:
        app.dependency_overrides.clear()


def test_candidate_sync_returns_503_when_pmis_is_unconfigured():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token",
        pmis_base_url="",
    )
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/sync/candidate/123"
            )

        assert response.status_code == 503
        assert response.json()["detail"] == (
            "PMIS integration is not configured"
        )
    finally:
        app.dependency_overrides.clear()


def test_candidate_sync_returns_502_on_pmis_failure():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token",
        pmis_base_url="http://pmis.test",
    )
    app.dependency_overrides[require_service_token] = lambda: None
    app.dependency_overrides[get_db] = override_get_db

    try:
        with patch(
            "app.api.routes.PMISSynchronizationService.sync_candidate",
            side_effect=PMISClientError("Simulated PMIS failure"),
        ):
            with TestClient(app) as client:
                response = client.post(
                    "/internal/v1/sync/candidate/123"
                )

        assert response.status_code == 502
        assert response.json()["detail"] == (
            "Unable to synchronize candidate from PMIS"
        )
    finally:
        app.dependency_overrides.clear()

def test_candidate_sync_rolls_back_on_database_failure():
    session_factory = get_session_factory()
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token",
        pmis_base_url="http://pmis.test",
    )
    app.dependency_overrides[require_service_token] = lambda: None
    app.dependency_overrides[get_db] = override_get_db

    candidate_id = "test-sync-rollback-candidate-001"

    try:
        with patch(
            "app.api.routes.PMISSynchronizationService.sync_candidate",
            side_effect=RuntimeError("Simulated synchronization failure"),
        ):
            with TestClient(
                app,
                raise_server_exceptions=False,
            ) as client:
                response = client.post(
                    "/internal/v1/sync/candidate/123"
                )

        assert response.status_code == 500

        with session_factory() as session:
            candidate = (
                session.query(CandidateProfile)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )
            assert candidate is None

    finally:
        app.dependency_overrides.clear()
    
def test_candidate_sync_rolls_back_partial_database_write():
    from app.repositories.candidate_repository import CandidateRepository

    session_factory = get_session_factory()
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token",
        pmis_base_url="http://pmis.test",
    )
    app.dependency_overrides[require_service_token] = lambda: None
    app.dependency_overrides[get_db] = override_get_db

    candidate_id = "test-sync-partial-rollback-001"

    def write_then_fail(session, *, user_id):
        CandidateRepository.upsert(
            session,
            source_candidate_id=candidate_id,
            education_data={},
            skills_data=["python"],
            preferences_data={},
        )
        session.flush()
        raise RuntimeError("Simulated failure after database write")

    try:
        with patch(
            "app.api.routes.PMISSynchronizationService.sync_candidate",
            side_effect=write_then_fail,
        ):
            with TestClient(
                app,
                raise_server_exceptions=False,
            ) as client:
                response = client.post(
                    "/internal/v1/sync/candidate/123"
                )

        assert response.status_code == 500

        with session_factory() as session:
            candidate = (
                session.query(CandidateProfile)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )
            assert candidate is None

    finally:
        app.dependency_overrides.clear()

        with session_factory() as session:
            candidate = (
                session.query(CandidateProfile)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )
            if candidate is not None:
                session.delete(candidate)
                session.commit()