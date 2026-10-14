
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CandidateProfile


class CandidateRepository:
    """Database operations for cached PMIS candidate profiles."""

    @staticmethod
    def upsert(
        session: Session,
        *,
        source_candidate_id: str,
        education_data: dict,
        skills_data: list,
        preferences_data: dict,
        profile_text: str | None = None,
        source_updated_at: datetime | None = None,
    ) -> CandidateProfile:
        """Insert or update a candidate profile.

        Embeddings are invalidated when the source profile content changes.
        The caller controls the transaction and must commit or roll back.
        """
        if not source_candidate_id.strip():
            raise ValueError("source_candidate_id cannot be empty")

        candidate = session.scalar(
            select(CandidateProfile).where(
                CandidateProfile.source_candidate_id
                == source_candidate_id
            )
        )

        if candidate is None:
            candidate = CandidateProfile(
                source_candidate_id=source_candidate_id,
                education_data=education_data,
                skills_data=skills_data,
                preferences_data=preferences_data,
                profile_text=profile_text,
                source_updated_at=source_updated_at,
            )
            session.add(candidate)
            return candidate

        content_changed = (
            candidate.education_data != education_data
            or candidate.skills_data != skills_data
            or candidate.preferences_data != preferences_data
            or candidate.profile_text != profile_text
        )

        candidate.education_data = education_data
        candidate.skills_data = skills_data
        candidate.preferences_data = preferences_data
        candidate.profile_text = profile_text
        candidate.source_updated_at = source_updated_at

        if content_changed:
            candidate.embedding = None
            candidate.embedding_model = None
            candidate.embedding_updated_at = None

        return candidate
