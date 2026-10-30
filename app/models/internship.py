
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Internship(Base):
    """Cached internship attributes used for candidate matching."""

    __tablename__ = "internship_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # Stable identifier from the source PMIS system.
    source_internship_id: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )

    organization_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)

    # Preserve source attributes until official mapping rules are confirmed.
    eligibility_data: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    skills_data: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list
    )
    location_data: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )

    # Replicated matching & display attributes
    course_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    course: Mapped[str | None] = mapped_column(String(255), nullable=True)
    specialization_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    specialization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    education_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qualification: Mapped[str | None] = mapped_column(String(255), nullable=True)
    field_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    field: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sector_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    sector: Mapped[str | None] = mapped_column(String(255), nullable=True)

    state_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    state_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    district_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    district_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    company_photo: Mapped[str | None] = mapped_column(String(500), nullable=True)
    mode_of_internship: Mapped[str | None] = mapped_column(String(100), nullable=True)
    internship_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    duration_of_internship: Mapped[int | None] = mapped_column(Integer, nullable=True)
    no_of_vacancies: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stipend_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    prefered_skill_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=list)
    perks: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)
    phase: Mapped[int | None] = mapped_column(Integer, nullable=True, default=1)
    status: Mapped[str | None] = mapped_column(String(50), nullable=True, default="Published")
    application_end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(384), nullable=True
    )

    # This is a source status, not an AI eligibility decision.
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    embedding_model: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    embedding_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_internship_catalog_is_active", "is_active"),
        Index("ix_internship_catalog_source_updated_at", "source_updated_at"),
        Index("ix_internship_catalog_status_phase", "status", "phase", "is_active"),
    )

