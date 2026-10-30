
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
        # Replicated fields:
        course_id: int | None = None,
        course: str | None = None,
        specialization_id: int | None = None,
        specialization: str | None = None,
        education_id: int | None = None,
        qualification: str | None = None,
        field_id: int | None = None,
        field: str | None = None,
        sector_id: int | None = None,
        sector: str | None = None,
        state_id: int | None = None,
        state_name: str | None = None,
        district_id: int | None = None,
        district_name: str | None = None,
        city: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        company_photo: str | None = None,
        mode_of_internship: str | None = None,
        internship_type: str | None = None,
        duration_of_internship: int | None = None,
        no_of_vacancies: int | None = None,
        stipend_total: float | None = None,
        prefered_skill_ids: list | None = None,
        perks: dict | None = None,
        phase: int | None = 1,
        status: str | None = "Published",
        application_end_date: datetime | None = None,
        embedding: list[float] | None = None,
    ) -> Internship:
        """Insert or update an internship with all replicated attributes."""
        if not source_internship_id.strip():
            raise ValueError("source_internship_id cannot be empty")

        if not title.strip():
            raise ValueError("title cannot be empty")

        eligibility_data = eligibility_data or {}
        skills_data = skills_data or []
        location_data = location_data or {}
        prefered_skill_ids = prefered_skill_ids or []
        perks = perks or {}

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
                course_id=course_id,
                course=course,
                specialization_id=specialization_id,
                specialization=specialization,
                education_id=education_id,
                qualification=qualification,
                field_id=field_id,
                field=field,
                sector_id=sector_id,
                sector=sector,
                state_id=state_id,
                state_name=state_name,
                district_id=district_id,
                district_name=district_name,
                city=city,
                latitude=latitude,
                longitude=longitude,
                company_photo=company_photo,
                mode_of_internship=mode_of_internship,
                internship_type=internship_type,
                duration_of_internship=duration_of_internship,
                no_of_vacancies=no_of_vacancies,
                stipend_total=stipend_total,
                prefered_skill_ids=prefered_skill_ids,
                perks=perks,
                phase=phase,
                status=status,
                application_end_date=application_end_date,
                embedding=embedding,
            )
            session.add(internship)
            return internship

        internship.title = title
        internship.organization_name = organization_name
        internship.eligibility_data = eligibility_data
        internship.skills_data = skills_data
        internship.location_data = location_data
        internship.description = description
        internship.is_active = is_active
        internship.source_updated_at = source_updated_at

        # Update replicated fields
        internship.course_id = course_id
        internship.course = course
        internship.specialization_id = specialization_id
        internship.specialization = specialization
        internship.education_id = education_id
        internship.qualification = qualification
        internship.field_id = field_id
        internship.field = field
        internship.sector_id = sector_id
        internship.sector = sector
        internship.state_id = state_id
        internship.state_name = state_name
        internship.district_id = district_id
        internship.district_name = district_name
        internship.city = city
        internship.latitude = latitude
        internship.longitude = longitude
        internship.company_photo = company_photo
        internship.mode_of_internship = mode_of_internship
        internship.internship_type = internship_type
        internship.duration_of_internship = duration_of_internship
        internship.no_of_vacancies = no_of_vacancies
        internship.stipend_total = stipend_total
        internship.prefered_skill_ids = prefered_skill_ids
        internship.perks = perks
        internship.phase = phase
        internship.status = status
        internship.application_end_date = application_end_date
        if embedding is not None:
            internship.embedding = embedding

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
