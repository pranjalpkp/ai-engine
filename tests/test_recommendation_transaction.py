
from app.db.session import get_session_factory
from app.models import CandidateProfile, Internship, RecommendationResult
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.internship_repository import InternshipRepository
from app.repositories.recommendation_repository import RecommendationRepository


def test_rollback_preserves_previous_recommendations():
    session_factory = get_session_factory()

    candidate_source_id = "test-rollback-candidate-001"
    internship_source_id = "test-rollback-internship-001"

    try:
        # Create isolated synthetic records and an initial recommendation.
        with session_factory() as session:
            candidate = CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_source_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )
            internship = InternshipRepository.upsert(
                session,
                source_internship_id=internship_source_id,
                title="Rollback Test Internship",
                skills_data=["python"],
                is_active=True,
            )
            session.flush()

            candidate_id = candidate.id
            internship_id = internship.id

            RecommendationRepository.replace_for_candidate(
                session,
                candidate_id=candidate_id,
                model_version="stable-v1",
                results=[
                    {
                        "internship_id": internship_id,
                        "structured_score": 0.8,
                        "semantic_score": 0.7,
                        "final_score": 0.76,
                        "eligibility_status": "unknown",
                        "reasons": ["SKILL_MATCH"],
                    }
                ],
            )
            session.commit()

            # Simulate a refresh that must not be retained.
            RecommendationRepository.replace_for_candidate(
                session,
                candidate_id=candidate_id,
                model_version="uncommitted-v2",
                results=[
                    {
                        "internship_id": internship_id,
                        "structured_score": 0.2,
                        "semantic_score": 0.3,
                        "final_score": 0.25,
                        "eligibility_status": "unknown",
                        "reasons": ["TEST_REFRESH"],
                    }
                ],
            )
            session.flush()

            # Roll back the replacement.
            session.rollback()

        # Verify persisted state using a fresh database session.
        with session_factory() as session:
            candidate = (
                session.query(CandidateProfile)
                .filter_by(source_candidate_id=candidate_source_id)
                .one()
            )

            saved = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=candidate.id,
                limit=10,
            )

            assert len(saved) == 1
            assert saved[0].model_version == "stable-v1"
            assert saved[0].final_score == 0.76
            assert saved[0].reasons == ["SKILL_MATCH"]

    finally:
        # Clean up only this test's synthetic records.
        with session_factory() as session:
            candidate = (
                session.query(CandidateProfile)
                .filter_by(source_candidate_id=candidate_source_id)
                .one_or_none()
            )

            if candidate is not None:
                session.query(RecommendationResult).filter_by(
                    candidate_id=candidate.id
                ).delete(synchronize_session=False)

            session.query(Internship).filter_by(
                source_internship_id=internship_source_id
            ).delete(synchronize_session=False)

            if candidate is not None:
                session.delete(candidate)

            session.commit()
