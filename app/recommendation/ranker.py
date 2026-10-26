from dataclasses import dataclass
import re
from typing import Iterable

from app.schemas.recommendations import CandidateProfile, InternshipProfile
from app.recommendation.semantic import SemanticScorer


TOKEN_RE = re.compile(r"[a-z0-9+#.]+", re.IGNORECASE)


def normalize(value: str | None) -> str:
    text = " ".join((value or "").casefold().split())
    cleaned = re.sub(r"^[\s\"'\\`,;]+|[\s\"'\\`,;]+$", "", text)
    return re.sub(r"\s+", "", cleaned)


def token_set(values: Iterable[str]) -> set[str]:
    tokens = set()
    for item in values:
        if not item:
            continue
        text = str(item).strip().strip("\"'\\`")
        if not text:
            continue
        chunks = re.split(r"(?:^|\s+)\d+\.\s*", text)
        for chunk in chunks:
            for part in chunk.split(","):
                norm = normalize(part)
                if norm:
                    tokens.add(norm)
    return tokens


def overlap_score(candidate_values: Iterable[str], internship_values: Iterable[str]) -> float:
    candidate = token_set(candidate_values)
    required = token_set(internship_values)
    if not required:
        return 0.0
    matched = len(candidate & required)
    if not matched:
        return 0.0
    # In PMIS, internship postings often combine core requirements, learning areas,
    # and keywords into the skills list. An intern matching 3 core skills demonstrates
    # strong role compatibility. Capping the required baseline avoids artificially
    # diluting the candidate match score down to 20-30% due to verbose skill lists.
    target_count = min(len(required), 3)
    return min(1.0, matched / target_count)


def location_priority(
    candidate: CandidateProfile,
    internship: InternshipProfile,
) -> int:
    """Return a tie-break priority without changing recommendation scores."""
    candidate_district = normalize(candidate.preferred_district)
    candidate_state = normalize(candidate.preferred_state)

    internship_districts = {
        normalize(value)
        for value in (internship.district, internship.camp_district)
        if value
    }
    internship_states = {
        normalize(value)
        for value in (internship.state, internship.camp_state)
        if value
    }

    if candidate_district and candidate_district in internship_districts:
        return 2

    if candidate_state and candidate_state in internship_states:
        return 1

    return 0



def text_for_candidate(candidate: CandidateProfile) -> str:
    return " ".join(
        [
            *candidate.skills,
            candidate.qualification or "",
            candidate.course or "",
            *candidate.specializations,
            *candidate.fields,
            *candidate.sectors,
            candidate.semantic_text,
        ]
    ).strip()


def text_for_internship(internship: InternshipProfile) -> str:
    return " ".join(
        [
            internship.title,
            *internship.skills,
            internship.qualification or "",
            internship.course or "",
            *internship.specializations,
            *internship.fields,
            *internship.sectors,
            internship.description,
        ]
    ).strip()


@dataclass(frozen=True)
class RankedInternship:
    internship_id: str
    structured_score: float
    semantic_score: float
    final_score: float
    eligibility_status: str
    reasons: list[str]


class HybridRanker:
    def __init__(
        self,
        structured_weight: float,
        semantic_weight: float,
        semantic_scorer: SemanticScorer,
    ) -> None:
        if not 0 <= structured_weight <= 1 or not 0 <= semantic_weight <= 1:
            raise ValueError("Weights must be between 0 and 1")
        if abs(structured_weight + semantic_weight - 1.0) > 1e-9:
            raise ValueError("Weights must sum to 1.0")
        self.structured_weight = structured_weight
        self.semantic_weight = semantic_weight
        self.semantic_scorer = semantic_scorer

    def _structured_score(
        self, candidate: CandidateProfile, internship: InternshipProfile
    ) -> tuple[float, list[str]]:
        components: list[tuple[str, float, float]] = []
        reasons: list[str] = []

        # Only score a field when the internship expresses a requirement/value.
        # Missing candidate information is not treated as a confirmed mismatch.
        if internship.skills:
            score = overlap_score(candidate.skills, internship.skills)
            components.append(("skills", score, 0.50))
            if score > 0:
                reasons.append("SKILL_MATCH")

        if internship.specializations and candidate.specializations:
            score = overlap_score(candidate.specializations, internship.specializations)
            components.append(("specialization", score, 0.15))
            if score > 0:
                reasons.append("SPECIALIZATION_MATCH")

        if (
            internship.course
            and normalize(internship.course) != "any"
            and candidate.course
        ):
            score = float(
                normalize(candidate.course) == normalize(internship.course)
            )
            components.append(("course", score, 0.15))
            if score:
                reasons.append("COURSE_MATCH")

        if internship.qualification and candidate.qualification:
            score = float(
                normalize(candidate.qualification) == normalize(internship.qualification)
            )
            components.append(("qualification", score, 0.10))
            if score:
                reasons.append("QUALIFICATION_MATCH")

        if internship.fields and candidate.fields:
            score = overlap_score(candidate.fields, internship.fields)
            components.append(("field", score, 0.05))
            if score > 0:
                reasons.append("FIELD_ALIGNMENT")

        if internship.sectors and candidate.sectors:
            score = overlap_score(candidate.sectors, internship.sectors)
            components.append(("sector", score, 0.05))
            if score > 0:
                reasons.append("SECTOR_ALIGNMENT")

        if not components:
            return 0.0, reasons

        # Renormalize across fields with enough data to compare. Missing profile
        # fields do not automatically reduce a candidate's score.
        total_weight = sum(weight for _, _, weight in components)
        score = sum(value * weight for _, value, weight in components) / total_weight
        return max(0.0, min(1.0, score)), reasons

    def rank(
        self,
        candidate: CandidateProfile,
        internships: list[InternshipProfile],
        top_k: int,
    ) -> list[RankedInternship]:
        candidate_text = text_for_candidate(candidate)
        results: list[RankedInternship] = []

        for internship in internships:
            # A closed/unpublished internship should not be recommended.
            if normalize(internship.status) not in {"published", "open", "active"}:
                continue
            # Officially ineligible is excluded; unknown remains labelled unknown.
            if internship.eligibility_status == "ineligible":
                continue

            structured_score, reasons = self._structured_score(candidate, internship)
            semantic_score = self.semantic_scorer.score(
                candidate_text, text_for_internship(internship)
            )
            final_score = (
                self.structured_weight * structured_score
                + self.semantic_weight * semantic_score
            )
            if semantic_score > 0:
                reasons.append("SEMANTIC_RELEVANCE")
            if internship.eligibility_status == "unknown":
                reasons.append("ELIGIBILITY_NOT_VERIFIED")

            results.append(
                RankedInternship(
                    internship_id=internship.internship_id,
                    structured_score=structured_score,
                    semantic_score=semantic_score,
                    final_score=final_score,
                    eligibility_status=internship.eligibility_status,
                    reasons=sorted(set(reasons)),
                )
            )

        # Preserve scores; use location only when final scores are equal.
        internships_by_id = {
            internship.internship_id: internship
            for internship in internships
        }

        results.sort(
            key=lambda item: (
                -item.final_score,
                -location_priority(
                    candidate,
                    internships_by_id[item.internship_id],
                ),
                item.internship_id,
            )
        )
        return results[:top_k]

