from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import check_database_connection
from app.core.security import require_service_token

from app.core.config import Settings, get_settings
from app.schemas.recommendations import (
    RankRequest,
    RankResponse,
    RecommendationItem,
    CandidateRecommendationRequest,
    CandidateRecommendationResponse,
    AppliedCandidateRankingRequest,
    AppliedCandidateRankingResponse,
)
from app.services.candidate_recommendation_service import CandidateRecommendationService

from typing import Any

from fastapi import Path, Query
from sqlalchemy.exc import SQLAlchemyError

from app.clients.pmis_client import PMISClient, PMISClientError
from app.services.pmis_mapper import PMISMappingError
from app.services.pmis_sync_service import (
    PMISSynchronizationError,
    PMISSynchronizationService,
)
from app.recommendation.ranker import HybridRanker
from app.recommendation.semantic import build_semantic_scorer
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.recommendation_service import RecommendationService

router = APIRouter()


def get_ranker(settings: Settings = Depends(get_settings)) -> HybridRanker:
    semantic_scorer = build_semantic_scorer(
        enabled=settings.semantic_enabled,
        model_name=settings.semantic_model_name,
    )
    if not settings.semantic_enabled:
        structured_weight = 1.0
        semantic_weight = 0.0
    else:
        structured_weight = settings.structured_weight
        semantic_weight = settings.semantic_weight

    return HybridRanker(
        structured_weight=structured_weight,
        semantic_weight=semantic_weight,
        semantic_scorer=semantic_scorer,
    )


@router.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready", tags=["health"])
def readiness(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    try:
        check_database_connection()
    except (SQLAlchemyError, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connection failed",
        )
    return {"status": "ready", "environment": settings.app_env}


import logging
logger = logging.getLogger("uvicorn.error")

@router.post(
    "/recommendations/rank",
    response_model=RankResponse,
    tags=["recommendations"],
    dependencies=[Depends(require_service_token)],
)
def rank_recommendations(
    request: RankRequest,
    settings: Settings = Depends(get_settings),
    ranker: HybridRanker = Depends(get_ranker),
) -> RankResponse:
    if not settings.weights_are_valid:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ranking weights must sum to 1.0",
        )

    logger.info(
        "RANK_REQUEST: candidate_id=%s skills=%s qualification=%s course=%s num_internships=%d",
        request.candidate.candidate_id,
        request.candidate.skills,
        request.candidate.qualification,
        request.candidate.course,
        len(request.internships),
    )

    ranked = ranker.rank(
        candidate=request.candidate,
        internships=request.internships,
        top_k=min(request.top_k, settings.max_recommendations),
    )

    for item in ranked[:5]:
        logger.info(
            "RANK_RESULT: candidate=%s internship=%s structured=%.4f final=%.4f reasons=%s",
            request.candidate.candidate_id,
            item.internship_id,
            item.structured_score,
            item.final_score,
            item.reasons,
        )

    return RankResponse(
        candidate_id=request.candidate.candidate_id,
        recommendations=[
            RecommendationItem(
                internship_id=item.internship_id,
                rank=index,
                structured_score=round(item.structured_score, 4),
                semantic_score=round(item.semantic_score, 4),
                final_score=round(item.final_score, 4),
                eligibility_status=item.eligibility_status,
                reasons=item.reasons,
                score_version="hybrid-v0.1",
            )
            for index, item in enumerate(ranked, start=1)
        ],
        ranking_version="hybrid-v0.1",
        semantic_enabled=settings.semantic_enabled,
    )


@router.post(
    "/recommendations/recommend-for-candidate",
    response_model=CandidateRecommendationResponse,
    tags=["recommendations"],
    dependencies=[Depends(require_service_token)],
)
def recommend_for_candidate(
    request: CandidateRecommendationRequest,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CandidateRecommendationResponse:
    """Recommend best matching internships directly from the AI Engine database."""
    semantic_scorer = build_semantic_scorer(
        enabled=settings.semantic_enabled,
        model_name=settings.semantic_model_name,
    )
    service = CandidateRecommendationService(semantic_scorer=semantic_scorer)
    return service.recommend(session=session, request=request)


@router.post(
    "/recommendations/rank-applied-candidates",
    response_model=AppliedCandidateRankingResponse,
    tags=["recommendations"],
    dependencies=[Depends(require_service_token)],
)
def rank_applied_candidates(
    request: AppliedCandidateRankingRequest,
    settings: Settings = Depends(get_settings),
) -> AppliedCandidateRankingResponse:
    """Rank applied candidates for an individual internship with HR-defined factor weights (Sector Excluded)."""
    semantic_scorer = build_semantic_scorer(
        enabled=settings.semantic_enabled,
        model_name=settings.semantic_model_name,
    )
    service = CandidateRecommendationService(semantic_scorer=semantic_scorer)
    return service.rank_applied_candidates(request=request)


@router.post(
    "/recommendations/rank-and-persist",
    response_model=RankResponse,
    tags=["recommendations"],
    dependencies=[Depends(require_service_token)],
)
def rank_and_persist_recommendations(
    request: RankRequest,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ranker: HybridRanker = Depends(get_ranker),
) -> RankResponse:
    if not settings.weights_are_valid:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ranking weights must sum to 1.0",
        )

    service = RecommendationService(ranker)

    try:
        ranked = service.rank_and_persist(
            session,
            candidate=request.candidate,
            internships=request.internships,
            top_k=min(
                request.top_k,
                settings.max_recommendations,
            ),
            model_version="hybrid-v0.1",
        )

        # Commit only after ranking and persistence both succeed.
        session.commit()

    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except Exception:
        session.rollback()
        raise

    return RankResponse(
        candidate_id=request.candidate.candidate_id,
        recommendations=[
            RecommendationItem(
                internship_id=item.internship_id,
                rank=index,
                structured_score=round(item.structured_score, 4),
                semantic_score=round(item.semantic_score, 4),
                final_score=round(item.final_score, 4),
                eligibility_status=item.eligibility_status,
                reasons=item.reasons,
                score_version="hybrid-v0.1",
            )
            for index, item in enumerate(ranked, start=1)
        ],
        ranking_version="hybrid-v0.1",
        semantic_enabled=settings.semantic_enabled,
    )
    

@router.post(
    "/recommendations/generate/{user_id}",
    response_model=RankResponse,
    tags=["recommendations"],
    dependencies=[Depends(require_service_token)],
)
def generate_recommendations_for_candidate(
    user_id: int = Path(gt=0),
    top_k: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ranker: HybridRanker = Depends(get_ranker),
) -> RankResponse:
    """Generate and persist recommendations from the cached catalogue."""
    if not settings.weights_are_valid:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ranking weights must sum to 1.0",
        )

    service = RecommendationService(ranker)

    try:
        ranked = service.generate_for_candidate(
            session,
            source_candidate_id=str(user_id),
            top_k=min(top_k, settings.max_recommendations),
            model_version="hybrid-v0.1",
        )
        session.commit()

    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Recommendation generation failed",
        ) from exc

    except Exception:
        session.rollback()
        raise

    return RankResponse(
        candidate_id=str(user_id),
        recommendations=[
            RecommendationItem(
                internship_id=item.internship_id,
                rank=index,
                structured_score=round(item.structured_score, 4),
                semantic_score=round(item.semantic_score, 4),
                final_score=round(item.final_score, 4),
                eligibility_status=item.eligibility_status,
                reasons=item.reasons,
                score_version="hybrid-v0.1",
            )
            for index, item in enumerate(ranked, start=1)
        ],
        ranking_version="hybrid-v0.1",
        semantic_enabled=settings.semantic_enabled,
    )

@router.post(
    "/sync/candidate/{user_id}",
    tags=["synchronization"],
    dependencies=[Depends(require_service_token)],
)
def sync_candidate_from_pmis(
    user_id: int = Path(gt=0),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Synchronize one candidate from PMIS."""
    if not settings.pmis_base_url.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PMIS integration is not configured",
        )

    try:
        with PMISClient(settings=settings) as client:
            service = PMISSynchronizationService(client)
            result = service.sync_candidate(
                session,
                user_id=user_id,
            )

        session.commit()
        return result

    except HTTPException:
        session.rollback()
        raise

    except (PMISClientError, PMISMappingError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to synchronize candidate from PMIS",
        ) from exc

    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Candidate synchronization failed",
        ) from exc

    except Exception:
        session.rollback()
        raise


@router.post(
    "/sync/internships",
    tags=["synchronization"],
    dependencies=[Depends(require_service_token)],
)
def sync_internships_from_pmis(
    page_size: int = Query(default=100, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Synchronize published internships from PMIS."""
    if not settings.pmis_base_url.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PMIS integration is not configured",
        )

    try:
        with PMISClient(settings=settings) as client:
            service = PMISSynchronizationService(client)
            result = service.sync_internships(
                session,
                page_size=page_size,
                search=search,
            )

        session.commit()
        return result

    except HTTPException:
        session.rollback()
        raise

    except (
        PMISClientError,
        PMISMappingError,
        PMISSynchronizationError,
    ) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to synchronize internships from PMIS",
        ) from exc

    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internship synchronization failed",
        ) from exc

    except Exception:
        session.rollback()
        raise


