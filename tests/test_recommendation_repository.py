
from sqlalchemy import delete, select

from app.db.session import get_session_factory
from app.models import CandidateProfile, Internship, RecommendationResult
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.internship_repository import InternshipRepository
from app.repositories.recommendation_repository import RecommendationRepository
import pytest

def test_recommendation_replacement_and_ranking():
    session_factory = get_session_factory()
    candidate_source_id = "test-reco-candidate-001"
    internship_source_ids = [
        "test-reco-internship-001",
        "test-reco-internship-002",
    ]

    try:
        with session_factory() as session:
            candidate = CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_source_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )

            internships = [
                InternshipRepository.upsert(
                    session,
                    source_internship_id=source_id,
                    title=f"Test Internship {index}",
                )
                for index, source_id in enumerate(internship_source_ids, start=1)
            ]

            session.flush()
            candidate_id = candidate.id
            internship_ids = [item.id for item in internships]

            count = RecommendationRepository.replace_for_candidate(
                session,
                candidate_id=candidate_id,
                model_version="test-v1",
                results=[
                    {
                        "internship_id": internship_ids[0],
                        "structured_score": 0.70,
                        "semantic_score": 0.80,
                        "final_score": 0.75,
                    },
                    {
                        "internship_id": internship_ids[1],
                        "structured_score": 0.90,
                        "semantic_score": 0.90,
                        "final_score": 0.90,
                    },
                ],
            )
            assert count == 2
            session.commit()

        with session_factory() as session:
            results = RecommendationRepository.get_for_candidate(
                session, candidate_id=candidate_id, limit=10
            )

            assert len(results) == 2
            assert results[0].final_score == 0.90
            assert results[0].rank == 1
            assert results[1].rank == 2

    finally:
        with session_factory() as session:
            session.execute(
                delete(RecommendationResult).where(
                    RecommendationResult.candidate_id.in_(
                        select(CandidateProfile.id).where(
                            CandidateProfile.source_candidate_id
                            == candidate_source_id
                        )
                    )
                )
            )
            session.execute(
                delete(Internship).where(
                    Internship.source_internship_id.in_(internship_source_ids)
                )
            )
            session.execute(
                delete(CandidateProfile).where(
                    CandidateProfile.source_candidate_id == candidate_source_id
                )
            )
            session.commit()
def test_recommendation_pagination():
    session_factory = get_session_factory()
    candidate_source_id = "test-reco-pagination-candidate"
    internship_source_ids = [
        f"test-reco-pagination-internship-{i}"
        for i in range(1, 5)
    ]

    try:
        with session_factory() as session:
            candidate = CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_source_id,
                education_data={},
                skills_data=["python"],
                preferences_data={},
            )

            internships = [
                InternshipRepository.upsert(
                    session,
                    source_internship_id=source_id,
                    title=f"Pagination Internship {index}",
                )
                for index, source_id in enumerate(
                    internship_source_ids, start=1
                )
            ]

            session.flush()
            candidate_id = candidate.id
            internship_ids = [item.id for item in internships]

            RecommendationRepository.replace_for_candidate(
                session,
                candidate_id=candidate_id,
                model_version="test-pagination-v1",
                results=[
                    {
                        "internship_id": internship_ids[i],
                        "structured_score": score,
                        "semantic_score": score,
                        "final_score": score,
                    }
                    for i, score in enumerate(
                        [0.9, 0.8, 0.7, 0.6]
                    )
                ],
            )
            session.commit()

        with session_factory() as session:
            first_page = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=candidate_id,
                limit=2,
                offset=0,
            )

            second_page = RecommendationRepository.get_for_candidate(
                session,
                candidate_id=candidate_id,
                limit=2,
                offset=2,
            )

            assert [item.rank for item in first_page] == [1, 2]
            assert [item.rank for item in second_page] == [3, 4]

            assert [item.final_score for item in first_page] == [
                0.9, 0.8
            ]
            assert [item.final_score for item in second_page] == [
                0.7, 0.6
            ]

    finally:
        with session_factory() as session:
            session.execute(
                delete(RecommendationResult).where(
                    RecommendationResult.candidate_id.in_(
                        select(CandidateProfile.id).where(
                            CandidateProfile.source_candidate_id
                            == candidate_source_id
                        )
                    )
                )
            )
            session.execute(
                delete(Internship).where(
                    Internship.source_internship_id.in_(
                        internship_source_ids
                    )
                )
            )
            session.execute(
                delete(CandidateProfile).where(
                    CandidateProfile.source_candidate_id
                    == candidate_source_id
                )
            )
            session.commit()


@pytest.mark.parametrize(
    ("limit", "offset", "error_message"),
    [
        (0, 0, "limit must be between 1 and 100"),
        (101, 0, "limit must be between 1 and 100"),
        (10, -1, "offset must be greater than or equal to 0"),
    ],
)
def test_recommendation_pagination_rejects_invalid_values(
    limit, offset, error_message
):
    with pytest.raises(ValueError, match=error_message):
        RecommendationRepository.get_for_candidate(
            None,
            candidate_id=1,
            limit=limit,
            offset=offset,
        )
