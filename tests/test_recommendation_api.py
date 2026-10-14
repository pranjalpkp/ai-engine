
import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db, get_session_factory
from app.main import app
from app.models import CandidateProfile as CandidateModel
from app.models import Internship, RecommendationResult
from app.api.routes import get_ranker
from app.recommendation.ranker import HybridRanker
from app.recommendation.semantic import DisabledSemanticScorer
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.internship_repository import InternshipRepository
from unittest.mock import patch
from app.core.security import require_service_token
from app.core.config import Settings, get_settings
from unittest.mock import patch

from app.repositories.recommendation_repository import (
    RecommendationRepository,
)

def make_test_ranker():
    return HybridRanker(
        structured_weight=0.65,
        semantic_weight=0.35,
        semantic_scorer=DisabledSemanticScorer(),
    )


def test_rank_and_persist_api_saves_recommendations():
    session_factory = get_session_factory()
    candidate_id = "test-api-candidate-001"
    internship_id = "test-api-internship-001"

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ranker] = make_test_ranker
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        with session_factory() as session:
            CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_id,
                title="Python Internship",
                skills_data=["python"],
                is_active=True,
            )
            session.commit()

        payload = {
            "candidate": {
                "candidate_id": candidate_id,
                "skills": ["python"],
            },
            "internships": [
                {
                    "internship_id": internship_id,
                    "title": "Python Internship",
                    "skills": ["python"],
                    "status": "published",
                }
            ],
            "top_k": 10,
        }

        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/recommendations/rank-and-persist",
                json=payload,
            )

        assert response.status_code == 200
        body = response.json()
        assert body["candidate_id"] == candidate_id
        assert len(body["recommendations"]) == 1
        assert body["recommendations"][0]["internship_id"] == internship_id
        assert body["recommendations"][0]["rank"] == 1

        # Verify that the API committed the result to PostgreSQL.
        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one()
            )
            saved = (
                session.query(RecommendationResult)
                .filter_by(candidate_id=candidate.id)
                .all()
            )
            assert len(saved) == 1
            assert saved[0].model_version == "hybrid-v0.1"

    finally:
        app.dependency_overrides.clear()
        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )
            if candidate is not None:
                session.query(RecommendationResult).filter_by(
                    candidate_id=candidate.id
                ).delete(synchronize_session=False)
                session.delete(candidate)

            session.query(Internship).filter_by(
                source_internship_id=internship_id
            ).delete(synchronize_session=False)
            session.commit()


def test_rank_and_persist_api_rejects_missing_candidate():
    session_factory = get_session_factory()

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ranker] = make_test_ranker
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        payload = {
            "candidate": {
                "candidate_id": "test-api-missing-candidate-001",
                "skills": ["python"],
            },
            "internships": [
                {
                    "internship_id": "test-api-missing-candidate-internship-001",
                    "title": "Python Internship",
                    "skills": ["python"],
                    "status": "published",
                }
            ],
            "top_k": 10,
        }

        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/recommendations/rank-and-persist",
                json=payload,
            )

        assert response.status_code == 422
        assert "Candidate must be synchronized" in response.json()["detail"]

    finally:
        app.dependency_overrides.clear()

def test_rank_and_persist_api_rolls_back_on_persistence_failure():
    session_factory = get_session_factory()
    candidate_id = "test-api-rollback-candidate-001"
    internship_id = "test-api-rollback-internship-001"

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ranker] = make_test_ranker
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        with session_factory() as session:
            CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_id,
                title="Rollback API Internship",
                skills_data=["python"],
                is_active=True,
            )
            session.commit()

        payload = {
            "candidate": {
                "candidate_id": candidate_id,
                "skills": ["python"],
            },
            "internships": [
                {
                    "internship_id": internship_id,
                    "title": "Rollback API Internship",
                    "skills": ["python"],
                    "status": "published",
                }
            ],
            "top_k": 10,
        }

        with patch.object(
            RecommendationRepository,
            "replace_for_candidate",
            side_effect=RuntimeError("Simulated persistence failure"),
        ):
            with TestClient(
                app,
                raise_server_exceptions=False,
            ) as client:
                response = client.post(
                    "/internal/v1/recommendations/rank-and-persist",
                    json=payload,
                )

        assert response.status_code == 500

        # Confirm no recommendation was committed by the failed request.
        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one()
            )
            saved = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=candidate.id,
                limit=10,
            )
            assert saved == []

    finally:
        app.dependency_overrides.clear()

        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )

            if candidate is not None:
                session.query(RecommendationResult).filter_by(
                    candidate_id=candidate.id
                ).delete(synchronize_session=False)
                session.delete(candidate)

            session.query(Internship).filter_by(
                source_internship_id=internship_id
            ).delete(synchronize_session=False)
            session.commit()



def test_rank_api_rejects_missing_token():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token"
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/recommendations/rank",
                json={},
            )

        assert response.status_code == 401
        assert response.json()["detail"] == "Missing service token"
    finally:
        app.dependency_overrides.clear()


def test_rank_api_rejects_invalid_token():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token"
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/recommendations/rank",
                json={},
                headers={
                    "Authorization": "Bearer wrong-token"
                },
            )

        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid service token"
    finally:
        app.dependency_overrides.clear()


def test_rank_api_accepts_valid_token():
    app.dependency_overrides[get_settings] = lambda: Settings(
        service_token="test-secret-token"
    )
    app.dependency_overrides[get_ranker] = make_test_ranker

    try:
        payload = {
            "candidate": {
                "candidate_id": "test-auth-candidate",
                "skills": ["python"],
            },
            "internships": [
                {
                    "internship_id": "test-auth-internship",
                    "title": "Python Internship",
                    "skills": ["python"],
                    "status": "published",
                }
            ],
            "top_k": 5,
        }

        with TestClient(app) as client:
            response = client.post(
                "/internal/v1/recommendations/rank",
                json=payload,
                headers={
                    "Authorization": "Bearer test-secret-token"
                },
            )

        assert response.status_code == 200
        assert response.json()["candidate_id"] == "test-auth-candidate"
    finally:
        app.dependency_overrides.clear()


def test_generate_recommendations_api_persists_top_results():
    session_factory = get_session_factory()
    candidate_id = "987654321001"
    internship_id = "test-generate-internship-001"

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ranker] = make_test_ranker
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        with session_factory() as session:
            CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_id,
                title="Python Internship",
                skills_data=["python"],
                is_active=True,
            )
            session.commit()

        
        with patch.object(
            InternshipRepository,
            "list_active",
            side_effect=lambda session, limit=500, offset=0: (
                [session.query(Internship).filter_by(
                    source_internship_id=internship_id
                ).one()]
                if offset == 0
                else []
            ),
        ):
            with TestClient(app) as client:
                response = client.post(
                    f"/internal/v1/recommendations/generate/{candidate_id}",
                    params={"top_k": 5},
                )


        assert response.status_code == 200, response.text

        body = response.json()
        assert body["candidate_id"] == candidate_id
        assert len(body["recommendations"]) == 1
        assert (
            body["recommendations"][0]["internship_id"]
            == internship_id
        )
        assert body["recommendations"][0]["rank"] == 1
        assert body["recommendations"][0]["structured_score"] == 1.0

        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one()
            )
            saved = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=candidate.id,
                limit=5,
            )
            assert len(saved) == 1
            assert saved[0].rank == 1

    finally:
        app.dependency_overrides.clear()

        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )

            if candidate is not None:
                session.query(RecommendationResult).filter_by(
                    candidate_id=candidate.id
                ).delete(synchronize_session=False)
                session.delete(candidate)

            session.query(Internship).filter_by(
                source_internship_id=internship_id
            ).delete(synchronize_session=False)

            session.commit()


def test_generate_recommendations_api_rejects_missing_candidate():
    session_factory = get_session_factory()
    candidate_id = "987654321002"

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ranker] = make_test_ranker
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        with session_factory() as session:
            existing = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )
            assert existing is None

        with TestClient(app) as client:
            response = client.post(
                f"/internal/v1/recommendations/generate/{candidate_id}",
                params={"top_k": 5},
            )

        assert response.status_code == 422
        assert (
            "Candidate must be synchronized"
            in response.json()["detail"]
        )

    finally:
        app.dependency_overrides.clear()


def test_generate_recommendations_api_rolls_back_on_persistence_failure():
    session_factory = get_session_factory()
    candidate_id = "987654321003"
    internship_id = "test-generate-rollback-internship-001"

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_ranker] = make_test_ranker
    app.dependency_overrides[require_service_token] = lambda: None

    try:
        with session_factory() as session:
            CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_id,
                title="Rollback Python Internship",
                skills_data=["python"],
                is_active=True,
            )
            session.commit()

        with patch.object(
            InternshipRepository,
            "list_active",
            side_effect=lambda session, limit=500, offset=0: (
                [
                    session.query(Internship)
                    .filter_by(source_internship_id=internship_id)
                    .one()
                ]
                if offset == 0
                else []
            ),
        ), patch.object(
            RecommendationRepository,
            "replace_for_candidate",
            side_effect=RuntimeError("Simulated persistence failure"),
        ):
            with TestClient(
                app,
                raise_server_exceptions=False,
            ) as client:
                response = client.post(
                    f"/internal/v1/recommendations/generate/{candidate_id}",
                    params={"top_k": 5},
                )

        assert response.status_code == 500

        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one()
            )
            saved = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=candidate.id,
                limit=5,
            )
            assert saved == []

    finally:
        app.dependency_overrides.clear()

        with session_factory() as session:
            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_id)
                .one_or_none()
            )

            if candidate is not None:
                session.query(RecommendationResult).filter_by(
                    candidate_id=candidate.id
                ).delete(synchronize_session=False)
                session.delete(candidate)

            session.query(Internship).filter_by(
                source_internship_id=internship_id
            ).delete(synchronize_session=False)

            session.commit()
