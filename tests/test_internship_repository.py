
from sqlalchemy import delete

from app.db.session import get_session_factory
from app.models import Internship
from app.repositories.internship_repository import InternshipRepository


def test_internship_upsert_round_trip():
    session_factory = get_session_factory()
    source_id = "test-internship-repository-001"

    try:
        with session_factory() as session:
            internship = InternshipRepository.upsert(
                session,
                source_internship_id=source_id,
                title="Test Python Internship",
                organization_name="Test Organization",
                skills_data=["python"],
                description="Synthetic test internship",
            )
            session.commit()
            database_id = internship.id

        with session_factory() as session:
            internship = InternshipRepository.upsert(
                session,
                source_internship_id=source_id,
                title="Updated Python Internship",
                organization_name="Test Organization",
                skills_data=["python", "sql"],
                description="Updated synthetic test internship",
            )
            session.commit()

            assert internship.id == database_id
            assert internship.title == "Updated Python Internship"
            assert internship.skills_data == ["python", "sql"]

    finally:
        with session_factory() as session:
            session.execute(
                delete(Internship).where(
                    Internship.source_internship_id == source_id
                )
            )
            session.commit()
