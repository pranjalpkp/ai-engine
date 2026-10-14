
from datetime import datetime, timezone
from math import isfinite

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RecommendationResult


class RecommendationRepository:
    """Persistence and retrieval for precomputed recommendations."""

    @staticmethod
    def replace_for_candidate(
        session: Session,
        *,
        candidate_id: int,
        results: list[dict],
        model_version: str,
    ) -> int:
        """Replace a candidate's current recommendations.

        Each result contains:
        internship_id, structured_score, semantic_score,
        final_score, eligibility_status, and reasons.

        The caller controls the transaction.
        """
        if not model_version.strip():
            raise ValueError("model_version cannot be empty")

        # Validate every result before changing existing records.
        seen_internship_ids = set()

        for result in results:
            required = {
                "internship_id",
                "structured_score",
                "final_score",
            }
            missing = required - result.keys()
            if missing:
                raise ValueError(
                    f"Missing required result fields: {sorted(missing)}"
                )

            internship_id = result["internship_id"]
            if internship_id in seen_internship_ids:
                raise ValueError("Duplicate internship_id in results")
            seen_internship_ids.add(internship_id)

            for field in ("structured_score", "final_score"):
                score = result[field]
                if not isinstance(score, (int, float)) or not isfinite(score):
                    raise ValueError(f"{field} must be a finite number")
                if not 0 <= score <= 1:
                    raise ValueError(f"{field} must be between 0 and 1")

            semantic_score = result.get("semantic_score")
            if semantic_score is not None:
                if (
                    not isinstance(semantic_score, (int, float))
                    or not isfinite(semantic_score)
                    or not 0 <= semantic_score <= 1
                ):
                    raise ValueError(
                        "semantic_score must be a finite number between 0 and 1"
                    )

            eligibility_status = result.get("eligibility_status", "unknown")
            if eligibility_status not in {"eligible", "ineligible", "unknown"}:
                raise ValueError("Invalid eligibility_status")

            reasons = result.get("reasons", [])
            if not isinstance(reasons, list) or not all(
                isinstance(reason, str) for reason in reasons
            ):
                raise ValueError("reasons must be a list of strings")

        # Delete existing records in the current transaction.
        # A subsequent commit by the caller makes the replacement atomic.
        session.query(RecommendationResult).filter(
            RecommendationResult.candidate_id == candidate_id
        ).delete(synchronize_session=False)

        now = datetime.now(timezone.utc)

        ranked_results = sorted(
            results,
            key=lambda item: (
                -item["final_score"],
                str(item["internship_id"]),
            ),
        )

        for rank, result in enumerate(ranked_results, start=1):
            session.add(
                RecommendationResult(
                    candidate_id=candidate_id,
                    internship_id=result["internship_id"],
                    structured_score=result["structured_score"],
                    semantic_score=result.get("semantic_score"),
                    final_score=result["final_score"],
                    rank=rank,
                    model_version=model_version,
                    eligibility_status=result.get(
                        "eligibility_status", "unknown"
                    ),
                    reasons=result.get("reasons", []),
                    computed_at=now,
                )
            )

        return len(results)

    @staticmethod
    def get_for_candidate(
        session: Session,
        *,
        candidate_id: int,
        limit: int = 20,
        offset: int = 0,
    ) -> list[RecommendationResult]:
        """Return the highest-ranked cached recommendations."""
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if offset < 0:
            raise ValueError(
                "offset must be greater than or equal to 0"
                )

        statement = (
            select(RecommendationResult)
            .where(RecommendationResult.candidate_id == candidate_id)
            .order_by(RecommendationResult.rank.asc())
            .offset(offset)
            .limit(limit)
        )

        return list(session.scalars(statement).all())
