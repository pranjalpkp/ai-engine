
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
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
    )
