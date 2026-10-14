import pytest

from app.db.session import get_session_factory
from app.recommendation.ranker import HybridRanker
from app.recommendation.semantic import DisabledSemanticScorer
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.internship_repository import InternshipRepository
from app.repositories.recommendation_repository import RecommendationRepository
from app.schemas.recommendations import CandidateProfile, InternshipProfile
from app.services.recommendation_service import RecommendationService


def test_rank_and_persist_recommendations():
    session_factory = get_session_factory()

    candidate_source_id = "test-service-candidate-001"
    internship_source_ids = [
        "test-service-internship-001",
        "test-service-internship-002",
    ]

    ranker = HybridRanker(
        structured_weight=0.65,
        semantic_weight=0.35,
        semantic_scorer=DisabledSemanticScorer(),
    )
    service = RecommendationService(ranker)

    try:
        with session_factory() as session:
            # Synchronize synthetic candidate data.
            CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_source_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )

            # Synchronize synthetic internship data.
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_source_ids[0],
                title="Python Internship",
                skills_data=["python"],
                is_active=True,
            )
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_source_ids[1],
                title="Java Internship",
                skills_data=["java"],
                is_active=True,
            )
            session.commit()

            candidate = CandidateProfile(
                candidate_id=candidate_source_id,
                skills=["python"],
            )

            internships = [
                InternshipProfile(
                    internship_id=internship_source_ids[0],
                    title="Python Internship",
                    skills=["python"],
                    status="published",
                ),
                InternshipProfile(
                    internship_id=internship_source_ids[1],
                    title="Java Internship",
                    skills=["java"],
                    status="published",
                ),
            ]

            # Run the real ranking and persistence flow.
            ranked = service.rank_and_persist(
                session,
                candidate=candidate,
                internships=internships,
                top_k=10,
                model_version="integration-test-v1",
            )
            session.commit()

            assert len(ranked) == 2
            assert ranked[0].internship_id == internship_source_ids[0]
            assert ranked[0].final_score >= ranked[1].final_score

            # Retrieve saved results using the database candidate ID.
            stored_candidate = (
                session.query(__import__(
                    "app.models", fromlist=["CandidateProfile"]
                ).CandidateProfile)
                .filter_by(source_candidate_id=candidate_source_id)
                .one()
            )

            saved = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=stored_candidate.id,
                limit=10,
            )

            assert len(saved) == 2
            assert saved[0].rank == 1
            assert saved[1].rank == 2
            assert saved[0].model_version == "integration-test-v1"
            assert saved[0].eligibility_status == "unknown"
            assert isinstance(saved[0].reasons, list)
            
            # Deactivate the Java internship in the database.
            InternshipRepository.upsert(
                session,
                source_internship_id=internship_source_ids[1],
                title="Java Internship",
                skills_data=["java"],
                is_active=False,)
            session.commit()

            # Recalculate recommendations using the same input profiles.
            ranked_after_deactivation = service.rank_and_persist(
                session,
                candidate=candidate,
                internships=internships,
                top_k=10,
                model_version="integration-test-v1",
                )
            session.commit()

            # Only the active Python internship should remain.
            assert len(ranked_after_deactivation) == 1
            assert ranked_after_deactivation[0].internship_id == internship_source_ids[0]

            refreshed_after_deactivation = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=stored_candidate.id, limit=10,
                )
            assert len(refreshed_after_deactivation) == 1
            assert refreshed_after_deactivation[0].rank == 1


            # Refresh the same candidate: rows should be replaced,
            # not duplicated.
            service.rank_and_persist(
                session,
                candidate=candidate,
                internships=internships,
                top_k=1,
                model_version="integration-test-v2",
            )
            session.commit()

            refreshed = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=stored_candidate.id,
                limit=10,
            )

            assert len(refreshed) == 1
            assert refreshed[0].rank == 1
            assert refreshed[0].model_version == "integration-test-v2"

    finally:
        # Remove only the synthetic test data.
        with session_factory() as session:
            from app.models import CandidateProfile as CandidateModel
            from app.models import Internship, RecommendationResult

            candidate = (
                session.query(CandidateModel)
                .filter_by(source_candidate_id=candidate_source_id)
                .one_or_none()
            )

            if candidate is not None:
                session.query(RecommendationResult).filter_by(
                    candidate_id=candidate.id
                ).delete(synchronize_session=False)

            session.query(Internship).filter(
                Internship.source_internship_id.in_(internship_source_ids)
            ).delete(synchronize_session=False)

            if candidate is not None:
                session.delete(candidate)

            session.commit()
