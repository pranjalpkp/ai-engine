
from app.db.session import get_session_factory
from app.repositories.candidate_repository import CandidateRepository


def test_candidate_upsert_round_trip():
    session_factory = get_session_factory()

    candidate_id = "test-candidate-repository-001"

    try:
        with session_factory() as session:
            candidate = CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_id,
                education_data={"level": "test"},
                skills_data=["python"],
                preferences_data={"location": ["test"]},
                profile_text="Test candidate profile",
            )
            session.commit()
            database_id = candidate.id

        with session_factory() as session:
            candidate = CandidateRepository.upsert(
                session,
                source_candidate_id=candidate_id,
                education_data={"level": "updated"},
                skills_data=["python", "sql"],
                preferences_data={"location": ["test"]},
                profile_text="Updated test candidate profile",
            )
            session.commit()

            assert candidate.id == database_id
            assert candidate.education_data == {"level": "updated"}
            assert candidate.skills_data == ["python", "sql"]

    finally:
        with session_factory() as session:
            from sqlalchemy import delete
            from app.models import CandidateProfile

            session.execute(
                delete(CandidateProfile).where(
                    CandidateProfile.source_candidate_id == candidate_id
                )
            )
            session.commit()
