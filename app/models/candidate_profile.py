
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class CandidateProfile(Base):
    """Cached candidate features used by the recommendation engine."""

    __tablename__ = "candidate_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # Stable identifier from the source PMIS system.
    source_candidate_id: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )

    # Flexible structured attributes until source mappings are confirmed.
    education_data: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    skills_data: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list
    )
    preferences_data: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )

    # Normalized text used for semantic matching.
    profile_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(384), nullable=True
    )

    # Track source changes and embedding freshness.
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
        Index("ix_candidate_profiles_source_updated_at", "source_updated_at"),
    )
