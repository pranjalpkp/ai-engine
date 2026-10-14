
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CandidateProfile as CandidateModel
from app.models import Internship, RecommendationResult
from app.recommendation.ranker import HybridRanker
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.internship_repository import InternshipRepository
from app.repositories.recommendation_repository import (
    RecommendationRepository,
)
from app.schemas.recommendations import (
    CandidateProfile as CandidateInput,
    InternshipProfile as InternshipInput,
)
from app.services.ranking_adapter import (
    candidate_to_ranking_profile,
    internship_to_ranking_profile,
)


class RecommendationService:
    """Coordinate hybrid ranking and recommendation persistence."""

    def __init__(self, ranker: HybridRanker) -> None:
        self.ranker = ranker

    def rank_and_persist(
        self,
        session: Session,
        *,
        candidate: CandidateInput,
        internships: list[InternshipInput],
        top_k: int = 20,
        model_version: str = "hybrid-v0.1",
    ) -> list:
        """Rank supplied profiles and persist results for a cached candidate.

        The candidate and internships must already exist in the database.
        The caller controls the transaction.
        """
        stored_candidate = (
            session.query(CandidateModel)
            .filter_by(source_candidate_id=candidate.candidate_id)
            .one_or_none()
        )

        if stored_candidate is None:
            raise ValueError(
                "Candidate must be synchronized to the database first"
            )

        internship_ids = list(dict.fromkeys(
            item.internship_id for item in internships
        ))

        stored_internships = {
            internship.source_internship_id: internship
            for internship in session.scalars(
                select(Internship).where(
                    Internship.source_internship_id.in_(internship_ids)
                )
            ).all()
        }

        missing = [
            internship_id
            for internship_id in internship_ids
            if internship_id not in stored_internships
        ]
        if missing:
            raise ValueError(
                f"Internships must be synchronized first: {missing[:5]}"
            )

        active_internships = [
            item
            for item in internships
            if stored_internships[item.internship_id].is_active
        ]

        ranked = self.ranker.rank(
            candidate=candidate,
            internships=active_internships,
            top_k=top_k,
        )

        records = [
            {
                "internship_id": stored_internships[item.internship_id].id,
                "structured_score": item.structured_score,
                "semantic_score": item.semantic_score,
                "final_score": item.final_score,
                "eligibility_status": item.eligibility_status,
                "reasons": item.reasons,
            }
            for item in ranked
        ]

        RecommendationRepository.replace_for_candidate(
            session,
            candidate_id=stored_candidate.id,
            results=records,
            model_version=model_version,
        )

        return ranked

    def generate_for_candidate(
        self,
        session: Session,
        *,
        source_candidate_id: str,
        top_k: int = 20,
        batch_size: int = 500,
        model_version: str = "hybrid-v0.1",
    ) -> list:
        """Rank the entire active catalogue and persist the global top results.

        All database changes remain in the caller's transaction.
        """
        if not 1 <= top_k <= 100:
            raise ValueError("top_k must be between 1 and 100")

        if not 1 <= batch_size <= 5000:
            raise ValueError("batch_size must be between 1 and 5000")

        candidate_model = (
            session.query(CandidateModel)
            .filter_by(source_candidate_id=source_candidate_id)
            .one_or_none()
        )

        if candidate_model is None:
            raise ValueError(
                "Candidate must be synchronized to the database first"
            )

        candidate = candidate_to_ranking_profile(candidate_model)
        best_by_id = {}
        offset = 0

        while True:
            batch = InternshipRepository.list_active(
                session,
                limit=batch_size,
                offset=offset,
            )

            if not batch:
                break

            profiles = [
                internship_to_ranking_profile(item)
                for item in batch
            ]

            # Each batch returns at most top_k candidates. Keeping the best
            # top_k seen so far is sufficient for the global top_k result.
            batch_ranked = self.ranker.rank(
                candidate=candidate,
                internships=profiles,
                top_k=top_k,
            )

            for result in batch_ranked:
                current = best_by_id.get(result.internship_id)

                if current is None or (
                    -result.final_score,
                    result.internship_id,
                ) < (
                    -current.final_score,
                    current.internship_id,
                ):
                    best_by_id[result.internship_id] = result

            best_by_id = dict(
                sorted(
                    best_by_id.items(),
                    key=lambda entry: (
                        -entry[1].final_score,
                        entry[0],
                    ),
                )[:top_k]
            )

            offset += len(batch)

        ranked = sorted(
            best_by_id.values(),
            key=lambda item: (-item.final_score, item.internship_id),
        )

        stored_internships = {
            item.source_internship_id: item
            for item in session.scalars(
                select(Internship).where(
                    Internship.source_internship_id.in_(
                        [item.internship_id for item in ranked]
                    )
                )
            ).all()
        }

        records = [
            {
                "internship_id": stored_internships[item.internship_id].id,
                "structured_score": item.structured_score,
                "semantic_score": item.semantic_score,
                "final_score": item.final_score,
                "eligibility_status": item.eligibility_status,
                "reasons": item.reasons,
            }
            for item in ranked
            if item.internship_id in stored_internships
        ]

        RecommendationRepository.replace_for_candidate(
            session,
            candidate_id=candidate_model.id,
            results=records,
            model_version=model_version,
        )

        return ranked
