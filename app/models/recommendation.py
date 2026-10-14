
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import JSONB

from app.db.session import Base


class RecommendationResult(Base):
    """Precomputed hybrid ranking for a candidate and internship."""

    __tablename__ = "recommendation_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    internship_id: Mapped[int] = mapped_column(
        ForeignKey("internship_catalog.id", ondelete="CASCADE"),
        nullable=False,
    )

    structured_score: Mapped[float] = mapped_column(
        Float, nullable=False
    )
    semantic_score: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    final_score: Mapped[float] = mapped_column(Float, nullable=False)

    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    model_version: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    
    eligibility_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unknown"
    )
    
    reasons: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list
    )

    __table_args__ = (
        UniqueConstraint(
            "candidate_id",
            "internship_id",
            name="uq_recommendation_candidate_internship",
        ),
        Index(
            "ix_recommendation_candidate_rank",
            "candidate_id",
            "rank",
        ),
        Index(
            "ix_recommendation_computed_at",
            "computed_at",
        ),
    )
