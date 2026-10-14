
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Internship


class InternshipRepository:
    """Database operations for cached PMIS internship records."""

    @staticmethod
    def upsert(
        session: Session,
        *,
        source_internship_id: str,
        title: str,
        organization_name: str | None = None,
        eligibility_data: dict | None = None,
        skills_data: list | None = None,
        location_data: dict | None = None,
        description: str | None = None,
        is_active: bool = True,
        source_updated_at: datetime | None = None,
    ) -> Internship:
        """Insert or update an internship.

        The caller owns the transaction and must commit or roll back.
        Embeddings are invalidated when matching content changes.
        """
        if not source_internship_id.strip():
            raise ValueError("source_internship_id cannot be empty")

        if not title.strip():
            raise ValueError("title cannot be empty")

        eligibility_data = eligibility_data or {}
        skills_data = skills_data or []
        location_data = location_data or {}

        internship = session.scalar(
            select(Internship).where(
                Internship.source_internship_id == source_internship_id
            )
        )

        if internship is None:
            internship = Internship(
                source_internship_id=source_internship_id,
                title=title,
                organization_name=organization_name,
                eligibility_data=eligibility_data,
                skills_data=skills_data,
                location_data=location_data,
                description=description,
                is_active=is_active,
                source_updated_at=source_updated_at,
            )
            session.add(internship)
            return internship

        content_changed = (
            internship.title != title
            or internship.organization_name != organization_name
            or internship.eligibility_data != eligibility_data
            or internship.skills_data != skills_data
            or internship.location_data != location_data
            or internship.description != description
        )

        internship.title = title
        internship.organization_name = organization_name
        internship.eligibility_data = eligibility_data
        internship.skills_data = skills_data
        internship.location_data = location_data
        internship.description = description
        internship.is_active = is_active
        internship.source_updated_at = source_updated_at

        if content_changed:
            internship.embedding = None
            internship.embedding_model = None
            internship.embedding_updated_at = None

        return internship

    @staticmethod
    def list_active(
        session: Session,
        *,
        limit: int = 500,
        offset: int = 0,
    ) -> list[Internship]:
        """Return a bounded, consistently ordered page of active internships."""
        if not 1 <= limit <= 5000:
            raise ValueError("limit must be between 1 and 5000")

        if offset < 0:
            raise ValueError("offset must be non-negative")

        statement = (
            select(Internship)
            .where(Internship.is_active.is_(True))
            .order_by(Internship.id.asc())
            .limit(limit)
            .offset(offset)
        )

        return list(session.scalars(statement).all())
