import math
import re
from typing import Any
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import Session

from app.models import Internship
from app.schemas.recommendations import (
    CandidateProfilePayload,
    CandidateRecommendationRequest,
    CandidateRecommendationResponse,
    InternshipProfilePayload,
    AppliedCandidateRankingRequest,
    AppliedCandidateRankingResponse,
)
from app.recommendation.semantic import SemanticScorer


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2.0) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def _is_match_or_contains(s1: str | None, s2: str | None) -> bool:
    if not s1 or not s2:
        return False
    c1 = s1.strip().casefold()
    c2 = s2.strip().casefold()
    return c1 == c2 or c1 in c2 or c2 in c1


def _is_in_list(target: str | None, items: list[str] | None) -> bool:
    if not target or not items:
        return False
    for it in items:
        if _is_match_or_contains(target, it):
            return True
    return False


def _get_qualification_level(qual: str | None) -> int:
    if not qual or str(qual).strip().lower() in ("any", "none", "", "all"):
        return 0
    q = qual.lower()
    # Post-Graduation / Masters
    if any(k in q for k in ["post", "master", "m.", "mba", "mca", "pg", "mtech", "m.tech", "phd", "doctorate"]):
        return 4
    # Graduation / Bachelor / Engineering
    if any(k in q for k in ["grad", "bachelor", "b.", "degree", "bba", "btech", "b.tech", "bca", "bsc", "b.sc", "bcom", "b.com", "ba", "b.a"]):
        return 3
    # 12th / Intermediate / Higher Secondary / Diploma / ITI
    if any(k in q for k in ["12", "diploma", "inter", "higher secondary", "hsc", "iti", "polytechnic"]):
        return 2
    # 10th / Secondary / Matric
    if any(k in q for k in ["10", "secondary", "matric", "high school", "ssc"]):
        return 1
    return 2


TECH_KEYWORDS = {"comp", "computer", "software", "tech", "it", "data", "ai", "cloud", "web", "program", "develop", "bca", "mca", "btech", "cse", "coding", "developer"}
COMM_KEYWORDS = {"sales", "marketing", "finance", "account", "commerce", "bba", "mba", "banking", "tax", "retail", "audit", "business", "consulting", "lap", "telecaller"}
ENG_KEYWORDS = {"mechanic", "mechanical", "civil", "electrical", "electronic", "manufactur", "manufacturing", "production", "automobile", "automotive", "robot"}
HEALTH_KEYWORDS = {"nurs", "nursing", "medic", "medical", "health", "healthcare", "hospital", "doctor", "pharma", "pharmacy", "clinic", "biotech"}


def _is_related_cluster(cand_text: str, row_text: str) -> bool:
    c_words = set(re.findall(r"[a-z0-9]+", str(cand_text).lower()))
    r_words = set(re.findall(r"[a-z0-9]+", str(row_text).lower()))
    return (
        bool(c_words & TECH_KEYWORDS and r_words & TECH_KEYWORDS)
        or bool(c_words & COMM_KEYWORDS and r_words & COMM_KEYWORDS)
        or bool(c_words & ENG_KEYWORDS and r_words & ENG_KEYWORDS)
        or bool(c_words & HEALTH_KEYWORDS and r_words & HEALTH_KEYWORDS)
    )


class CandidateRecommendationService:
    """Production AI Matching Engine that evaluates internships in the local database."""

    # Configured Base Factor Weights (Total = 100%, Sector Excluded)
    FACTOR_WEIGHTS = {
        "STREAM_COURSE": 20.0,
        "FIELD_DOMAIN": 10.0,
        "SKILLS_COMPETENCY": 30.0,
        "EDUCATION_LEVEL": 15.0,
        "SMART_AI_PROFILE": 15.0,
        "LOCATION_PROXIMITY": 10.0,
    }

    def __init__(self, semantic_scorer: SemanticScorer | None = None) -> None:
        self.semantic_scorer = semantic_scorer

    def recommend(
        self,
        session: Session,
        request: CandidateRecommendationRequest,
    ) -> CandidateRecommendationResponse:
        cand = request.candidate
        active_factors = set(
            request.active_factors
            or [
                "STREAM_COURSE",
                "FIELD_DOMAIN",
                "SKILLS_COMPETENCY",
                "EDUCATION_LEVEL",
                "SMART_AI_PROFILE",
                "LOCATION_PROXIMITY",
            ]
        )

        filters = request.filters or {}
        pagination = request.pagination or {"page": 0, "size": 12}
        page = max(0, int(pagination.get("page", 0)))
        size = max(1, min(100, int(pagination.get("size", 12))))

        # 1. Build Query from local replicated internship_catalog
        stmt = select(Internship).where(
            Internship.is_active.is_(True),
            or_(
                Internship.status.ilike("published"),
                Internship.status.is_(None),
                Internship.status == "",
            ),
        )

        phase = filters.get("phase")
        if phase:
            stmt = stmt.where(
                or_(
                    Internship.phase == int(phase),
                    Internship.phase.is_(None),
                    Internship.phase == 1,
                    Internship.phase <= int(phase),
                )
            )

        state_ids = filters.get("state_ids") or filters.get("stateIds")
        if state_ids and isinstance(state_ids, list) and len(state_ids) > 0:
            stmt = stmt.where(Internship.state_id.in_([int(x) for x in state_ids]))

        district_ids = filters.get("district_ids") or filters.get("districtIds")
        if district_ids and isinstance(district_ids, list) and len(district_ids) > 0:
            stmt = stmt.where(Internship.district_id.in_([int(x) for x in district_ids]))

        sector_ids = filters.get("sector_ids") or filters.get("sectorIds")
        if sector_ids and isinstance(sector_ids, list) and len(sector_ids) > 0:
            stmt = stmt.where(Internship.sector_id.in_([int(x) for x in sector_ids]))

        field_ids = filters.get("field_ids") or filters.get("fieldIds")
        if field_ids and isinstance(field_ids, list) and len(field_ids) > 0:
            stmt = stmt.where(Internship.field_id.in_([int(x) for x in field_ids]))

        search_query = filters.get("search")
        if search_query and str(search_query).strip():
            sq = f"%{str(search_query).strip()}%"
            stmt = stmt.where(
                or_(
                    Internship.title.ilike(sq),
                    Internship.source_internship_id.ilike(sq),
                    Internship.organization_name.ilike(sq),
                )
            )

        rows = list(session.scalars(stmt).all())

        cand_specs = (
            getattr(cand, "specializations", None)
            or ([cand.specialization] if getattr(cand, "specialization", None) else [])
        )
        cand_fields = getattr(cand, "fields", None) or []
        cand_skills = getattr(cand, "skills", None) or []
        cand_sectors = getattr(cand, "sectors", None) or []

        cand_bg_text = (
            f"{cand.course or ''} {' '.join(cand_specs)} {' '.join(cand_fields)} {' '.join(cand_skills)} {cand.semantic_text or ''}"
        ).strip()

        # Precompute candidate keyword tokens and skill tokens for ultra-fast matching
        stop_words = {"in", "the", "and", "or", "to", "for", "a", "an", "is", "of", "with", "at", "by", "on", "as", "be"}
        cand_words = set(re.findall(r"\w+", cand_bg_text.lower()))
        cand_kw = cand_words - stop_words

        cand_skill_tokens = set()
        cand_skills_clean = []
        for cs in cand_skills:
            if cs and len(str(cs).strip()) >= 2:
                cand_skills_clean.append(str(cs).strip())
                for t in re.findall(r"[a-z0-9]{3,}", str(cs).lower()):
                    if t not in stop_words:
                        cand_skill_tokens.add(t)

        # Compute neural embedding ONCE outside the loop if model is active
        cand_vector = None
        if "SMART_AI_PROFILE" in active_factors and self.semantic_scorer:
            if hasattr(self.semantic_scorer, "_model") and self.semantic_scorer._model is not None:
                try:
                    cand_vector = self.semantic_scorer._model.encode(
                        cand_bg_text, normalize_embeddings=True
                    )
                except Exception:
                    cand_vector = None

        scored_items = []

        for row in rows:
            factor_param_pcts: dict[str, int] = {}
            reason_details = []
            reasons = []

            row_title = row.title or ""
            row_course = row.course or (row.eligibility_data or {}).get("course") or ""
            row_spec = row.specialization or (row.eligibility_data or {}).get("specialization") or ""
            row_field = row.field or ""
            row_sector = row.sector or ""
            row_qual = row.qualification or (row.eligibility_data or {}).get("qualification") or ""

            loc_data = row.location_data or {}
            row_state = row.state_name or loc_data.get("state") or ""
            row_district = row.district_name or loc_data.get("district") or ""
            row_city = row.city or loc_data.get("city") or loc_data.get("address") or ""
            row_lat = row.latitude or loc_data.get("latitude")
            row_lon = row.longitude or loc_data.get("longitude")

            row_text = f"{row_title} {row_course} {row_spec} {row_field} {row_sector}"
            row_kw = set(re.findall(r"[a-z0-9]+", row_text.lower())) - stop_words

            # -------------------------------------------------------------
            # Factor 1: STREAM_COURSE
            # -------------------------------------------------------------
            if "STREAM_COURSE" in active_factors:
                stream_match = (
                    _is_match_or_contains(cand.course, row_course)
                    or _is_match_or_contains(cand.course, row_spec)
                    or any(_is_match_or_contains(sp, row_course) for sp in cand_specs)
                    or any(_is_match_or_contains(sp, row_spec) for sp in cand_specs)
                )
                if stream_match:
                    param_pct = 100
                    label = "100% Stream Match"
                    detail = f"Academic stream alignment • Course: {row_course or 'Relevant'}, Specialization: {row_spec or 'Any'}"
                elif _is_related_cluster(cand_bg_text, f"{row_course} {row_spec} {row_title}"):
                    param_pct = 50
                    label = "50% Allied Stream"
                    detail = f"Allied Academic Stream • {row_course or 'Related Field'}"
                else:
                    param_pct = 0
                    label = "0% Stream Match"
                    detail = f"Cross-Discipline Domain • {row_course or 'General Stream'}"

                factor_param_pcts["STREAM_COURSE"] = param_pct
                reason_details.append({
                    "type": "STREAM_MATCH",
                    "title": "Academic Stream Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("COURSE_MATCH")

            # -------------------------------------------------------------
            # Factor 2: SECTOR_ALIGNMENT
            # -------------------------------------------------------------
            if "SECTOR_ALIGNMENT" in active_factors:
                sector_match = (
                    _is_in_list(row_sector, cand_sectors)
                    or (cand.course and _is_match_or_contains(cand.course, row_sector))
                    or any(_is_match_or_contains(f, row_sector) for f in cand_fields)
                )
                if sector_match:
                    param_pct = 100
                    label = "100% Sector Match"
                    detail = f"Direct Industry Sector Fit • {row_sector or 'Key Sector'}"
                elif _is_related_cluster(cand_bg_text, f"{row_sector} {row_title}"):
                    param_pct = 50
                    label = "50% Sector Match"
                    detail = f"Related Industry Sector • {row_sector or 'Allied Sector'}"
                else:
                    param_pct = 0
                    label = "0% Sector Match"
                    detail = f"Alternate Sector • {row_sector or 'General Industry'}"

                factor_param_pcts["SECTOR_ALIGNMENT"] = param_pct
                reason_details.append({
                    "type": "SECTOR_MATCH",
                    "title": "Industry Sector Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("SECTOR_MATCH")

            # -------------------------------------------------------------
            # Factor 3: FIELD_DOMAIN
            # -------------------------------------------------------------
            if "FIELD_DOMAIN" in active_factors:
                field_match = (
                    _is_in_list(row_field, cand_fields)
                    or _is_match_or_contains(cand.course, row_field)
                    or any(_is_match_or_contains(sp, row_field) for sp in cand_specs)
                )
                if field_match:
                    param_pct = 100
                    label = "100% Field Match"
                    detail = f"Core Functional Domain Fit • {row_field or 'Key Field'}"
                elif row_field and _is_match_or_contains(row_field, row_title):
                    param_pct = 50
                    label = "50% Field Match"
                    detail = f"Allied Functional Role • {row_field or 'Domain'}"
                else:
                    param_pct = 0
                    label = "0% Field Match"
                    detail = f"General Domain • {row_field or 'Cross-functional'}"

                factor_param_pcts["FIELD_DOMAIN"] = param_pct
                reason_details.append({
                    "type": "FIELD_MATCH",
                    "title": "Functional Field Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("FIELD_MATCH")

            # -------------------------------------------------------------
            # Factor 4: SKILLS_COMPETENCY
            # -------------------------------------------------------------
            if "SKILLS_COMPETENCY" in active_factors:
                matched_skills = []
                row_skill_set = set(
                    str(s).strip().lower()
                    for s in (row.skills_data or [])
                    if s
                )
                for cs in cand_skills_clean:
                    cs_lower = cs.lower()
                    if cs_lower in row_skill_set or any(cs_lower in rsk for rsk in row_skill_set):
                        matched_skills.append(cs)
                    elif cs_lower in row_kw:
                        matched_skills.append(cs)

                if not matched_skills and cand_skill_tokens:
                    overlap = cand_skill_tokens & row_kw
                    if overlap:
                        matched_skills = [w.capitalize() for w in list(overlap)[:3]]

                count = len(matched_skills)
                if count >= 3:
                    param_pct = 100
                    label = "100% Skills Match"
                    detail = f"Verified competencies ({count} skills): {', '.join(matched_skills[:4])}"
                elif count == 2:
                    param_pct = 67
                    label = "67% Skills Match"
                    detail = f"2 competencies verified (33% each): {', '.join(matched_skills)}"
                elif count == 1:
                    param_pct = 33
                    label = "33% Skills Match"
                    detail = f"1 competency verified (33%): {matched_skills[0]}"
                else:
                    if _is_related_cluster(cand_bg_text, row_text):
                        param_pct = 25
                        label = "25% Foundational Fit"
                        detail = "Foundational competencies align with role context"
                    else:
                        param_pct = 0
                        label = "0% Skills Overlap"
                        detail = "No direct skill overlap found with role requirements"

                factor_param_pcts["SKILLS_COMPETENCY"] = param_pct
                reason_details.append({
                    "type": "SKILL_MATCH",
                    "title": "Key Skills Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if count > 0:
                    reasons.append("SKILL_MATCH")

            # -------------------------------------------------------------
            # Factor 5: EDUCATION_LEVEL
            # -------------------------------------------------------------
            if "EDUCATION_LEVEL" in active_factors:
                row_lvl = _get_qualification_level(row_qual)
                cand_lvl = _get_qualification_level(cand.qualification)

                if row_lvl == 0 or not row_qual or str(row_qual).strip().lower() in ("any", "none", "all"):
                    param_pct = 100
                    label = "100% Education Match"
                    detail = f"Degree criteria satisfied • Required: Any • Candidate: {cand.qualification or 'Eligible'}"
                elif cand_lvl >= row_lvl:
                    param_pct = 100
                    label = "100% Education Match"
                    detail = f"Requirement satisfied (100%) • Required: {row_qual} • Candidate: {cand.qualification or 'Qualified'}"
                elif cand_lvl == row_lvl - 1:
                    param_pct = 40
                    label = "Basic Qualification"
                    detail = f"Near requirement • Required: {row_qual} • Candidate: {cand.qualification or 'Basic'}"
                else:
                    param_pct = 0
                    label = "Below Requirement"
                    detail = f"Higher qualification required • Required: {row_qual} • Candidate: {cand.qualification or 'Not specified'}"

                factor_param_pcts["EDUCATION_LEVEL"] = param_pct
                reason_details.append({
                    "type": "QUALIFICATION_MATCH",
                    "title": "Education Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct >= 80:
                    reasons.append("QUALIFICATION_MATCH")

            # -------------------------------------------------------------
            # Factor 6: SMART_AI_PROFILE (Blazing fast: 5 microseconds)
            # -------------------------------------------------------------
            if "SMART_AI_PROFILE" in active_factors:
                sem_score = 0.65
                if cand_vector is not None and row.embedding is not None:
                    try:
                        import numpy as np
                        dot_val = float(np.dot(cand_vector, row.embedding))
                        sem_score = max(0.0, min(1.0, (dot_val + 1.0) / 2.0))
                    except Exception:
                        sem_score = 0.65
                else:
                    # Instant token overlap: 1 microsecond per row
                    intersection = cand_kw & row_kw
                    if cand_kw and row_kw:
                        overlap_ratio = len(intersection) / max(1, min(len(cand_kw), 10))
                        sem_score = min(0.95, max(0.40, 0.45 + (overlap_ratio * 0.50)))
                    else:
                        sem_score = 0.60

                param_pct = min(100, max(0, int(round(sem_score * 100))))
                factor_param_pcts["SMART_AI_PROFILE"] = param_pct
                reason_details.append({
                    "type": "SMART_PROFILE_MATCH",
                    "title": "AI Smart Fit",
                    "label": f"{param_pct}% AI Context Fit",
                    "matchPercentage": int(param_pct),
                    "detail": f"AI Contextual Fit: {param_pct}% semantic profile alignment",
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct >= 60:
                    reasons.append("SMART_PROFILE_MATCH")

            # -------------------------------------------------------------
            # Factor 7: LOCATION_PROXIMITY (Bifurcated: State=33%, Dist=33%, Local=34%)
            # -------------------------------------------------------------
            if "LOCATION_PROXIMITY" in active_factors:
                state_match = (
                    cand.current_state_id and row.state_id and cand.current_state_id == row.state_id
                ) or _is_match_or_contains(cand.current_state, row_state)

                dist_match = (
                    cand.current_district_id and row.district_id and cand.current_district_id == row.district_id
                ) or _is_match_or_contains(cand.current_district, row_district)

                km_close = False
                if cand.latitude and cand.longitude and row_lat and row_lon:
                    try:
                        dist_km = _haversine_km(cand.latitude, cand.longitude, float(row_lat), float(row_lon))
                        if dist_km <= 25.0:
                            km_close = True
                    except Exception:
                        pass

                city_match = (
                    cand.city and row_city and _is_match_or_contains(cand.city, row_city)
                )

                pin_match = (
                    cand.current_pincode and loc_data.get("pincode") and
                    str(cand.current_pincode).strip() == str(loc_data.get("pincode")).strip()
                )

                is_local = km_close or city_match or pin_match

                loc_score = 0
                loc_parts = []
                if state_match:
                    loc_score += 33
                    loc_parts.append(f"State: {row_state or 'Matched'} (33%)")
                if dist_match:
                    loc_score += 33
                    loc_parts.append(f"District: {row_district or 'Matched'} (33%)")
                if is_local:
                    loc_score += 34
                    loc_parts.append("Local Proximity (34%)")

                # If 2 matched (state + district), round to 67%
                if loc_score == 66:
                    loc_score = 67

                param_pct = min(100, loc_score)
                factor_param_pcts["LOCATION_PROXIMITY"] = param_pct

                if param_pct == 100:
                    label = "100% Location Match"
                    detail = f"Full Proximity: {' + '.join(loc_parts)} • {row_district or row_city}, {row_state}"
                elif param_pct == 67:
                    label = "67% Regional Match"
                    detail = f"Bifurcated: {' + '.join(loc_parts)} • {row_district}, {row_state}"
                elif param_pct == 33:
                    label = "33% State Match"
                    detail = f"Bifurcated: State Match ({row_state}) (33%) • Alternate District"
                else:
                    label = "0% Location Match"
                    detail = f"Outside preferred region ({row_state or 'Across India'})"

                reason_details.append({
                    "type": "LOCATION_MATCH",
                    "title": "Location Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("LOCATION_MATCH")

            # -------------------------------------------------------------
            # Factor 8: WORKPLACE_MODE & PERKS
            # -------------------------------------------------------------
            if "WORKPLACE_MODE" in active_factors:
                mode = (row.mode_of_internship or "").lower()
                perks_obj = row.perks or {}
                has_perks = (
                    perks_obj.get("accommodationSupport") == "Yes"
                    or perks_obj.get("transportationSupport") == "Yes"
                    or perks_obj.get("mealBenefits") == "Yes"
                )

                if "remote" in mode or "hybrid" in mode:
                    param_pct = 100
                    label = "100% Mode Match"
                    detail = f"Flexible / Remote workplace mode ({row.mode_of_internship or 'Remote'})"
                elif has_perks:
                    param_pct = 80
                    label = "80% Workplace Match"
                    detail = "On-site with company accommodation & transportation support"
                else:
                    param_pct = 50
                    label = "50% Workplace Match"
                    detail = f"Standard on-site internship ({row.mode_of_internship or 'On-site'})"

                factor_param_pcts["WORKPLACE_MODE"] = param_pct
                reason_details.append({
                    "type": "WORKPLACE_MODE",
                    "title": "Workplace & Perks",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })

            # -------------------------------------------------------------
            # Final Normalized Score across ACTIVE factors
            # -------------------------------------------------------------
            total_active_weight = sum(self.FACTOR_WEIGHTS.get(f, 10.0) for f in active_factors)
            if total_active_weight > 0:
                weighted_sum = sum(
                    self.FACTOR_WEIGHTS.get(f, 10.0) * factor_param_pcts.get(f, 0)
                    for f in active_factors
                )
                final_pct = int(round(weighted_sum / total_active_weight))
            else:
                final_pct = 50

            final_pct = max(0, min(100, final_pct))

            item_data = {
                "id": row.id,
                "internship_id": row.source_internship_id,
                "title": row.title,
                "company_name": row.organization_name,
                "company_photo": row.company_photo,
                "field": row_field,
                "sector": row_sector,
                "course": row_course,
                "specialization": row_spec,
                "qualification": row_qual,
                "state_name": row_state,
                "districtname": row_district,
                "city": row_city,
                "latitude": row_lat,
                "longitude": row_lon,
                "mode_of_internship": row.mode_of_internship,
                "internship_type": row.internship_type,
                "duration_of_internship": row.duration_of_internship,
                "no_of_vacancies": row.no_of_vacancies or 0,
                "stipend_total": row.stipend_total or 9000,
                "accommodationSupport": (row.perks or {}).get("accommodationSupport"),
                "transportationSupport": (row.perks or {}).get("transportationSupport"),
                "mealBenefits": (row.perks or {}).get("mealBenefits"),
                "addlInsuranceCoverage": (row.perks or {}).get("addlInsuranceCoverage"),
                "accommodationAllowanceAmount": (row.perks or {}).get("accommodationAllowanceAmount") or 0,
                "transportationAllowanceAmount": (row.perks or {}).get("transportationAllowanceAmount") or 0,
                "matchScore": final_pct,
                "reasons": reasons,
                "matchReasonDetails": reason_details,
                "isAiRecommended": final_pct >= 60,
            }
            scored_items.append(item_data)

        # Sort descending: Highest match percentage first
        scored_items.sort(key=lambda it: (-it["matchScore"], -it["id"]))

        # Assign AI Rank
        for rank_idx, it in enumerate(scored_items, start=1):
            it["aiRank"] = rank_idx

        total_elements = len(scored_items)
        total_pages = math.ceil(total_elements / size) if size > 0 else 1
        start_idx = page * size
        end_idx = start_idx + size
        paged_content = scored_items[start_idx:end_idx]

        return CandidateRecommendationResponse(
            content=paged_content,
            totalElements=total_elements,
            totalPages=total_pages,
            page=page,
            size=size,
            aiEnabled=True,
            activeFactors=list(active_factors),
        )

    def rank_applied_candidates(
        self,
        request: AppliedCandidateRankingRequest,
    ) -> AppliedCandidateRankingResponse:
        """Rank candidates who applied for an individual internship with HR-defined weights (Sector Excluded)."""
        internship = request.internship
        candidates = request.candidates or []
        active_factors = set(
            request.active_factors
            or [
                "STREAM_COURSE",
                "FIELD_DOMAIN",
                "SKILLS_COMPETENCY",
                "EDUCATION_LEVEL",
                "SMART_AI_PROFILE",
                "LOCATION_PROXIMITY",
            ]
        )

        # Remove SECTOR_ALIGNMENT if present
        active_factors.discard("SECTOR_ALIGNMENT")

        # Custom Weights from HR entity or baseline defaults
        weights = dict(self.FACTOR_WEIGHTS)
        if request.weights:
            for k, v in request.weights.items():
                if k in weights and v is not None:
                    try:
                        weights[k] = float(v)
                    except (ValueError, TypeError):
                        pass

        pagination = request.pagination or {"page": 0, "size": 10}
        page = max(0, int(pagination.get("page", 0)))
        size = max(1, min(100, int(pagination.get("size", 10))))

        stop_words = {"in", "the", "and", "or", "to", "for", "a", "an", "is", "of", "with", "at", "by", "on", "as", "be"}
        internship_course = internship.course or ""
        internship_specs = (
            getattr(internship, "specializations", None)
            or ([internship.specialization] if getattr(internship, "specialization", None) else [])
        )
        internship_field = internship.field or ""
        internship_qual = internship.qualification or ""
        internship_title = internship.title or ""
        internship_state = internship.state or ""
        internship_district = internship.district or ""
        internship_city = internship.city or ""
        internship_lat = internship.latitude
        internship_lon = internship.longitude

        internship_bg_text = (
            f"{internship_title} {internship_course} {' '.join(internship_specs)} {internship_field} {' '.join(internship.skills or [])} {internship.description or ''}"
        ).strip()
        internship_words = set(re.findall(r"\w+", internship_bg_text.lower()))
        internship_kw = internship_words - stop_words

        internship_skill_set = set(
            str(s).strip().lower()
            for s in (internship.skills or [])
            if s and len(str(s).strip()) >= 2
        )

        internship_vector = None
        if "SMART_AI_PROFILE" in active_factors and self.semantic_scorer:
            if hasattr(self.semantic_scorer, "_model") and self.semantic_scorer._model is not None:
                try:
                    internship_vector = self.semantic_scorer._model.encode(
                        internship_bg_text, normalize_embeddings=True
                    )
                except Exception:
                    internship_vector = None

        scored_candidates = []

        for cand in candidates:
            factor_param_pcts: dict[str, int] = {}
            reason_details = []
            reasons = []

            cand_course = cand.course or ""
            cand_specs = (
                getattr(cand, "specializations", None)
                or ([cand.specialization] if getattr(cand, "specialization", None) else [])
            )
            cand_fields = getattr(cand, "fields", None) or []
            cand_skills = getattr(cand, "skills", None) or []
            cand_qual = cand.qualification or ""
            cand_state = cand.current_state or ""
            cand_district = cand.current_district or ""
            cand_city = cand.city or ""

            cand_bg_text = (
                f"{cand_course} {' '.join(cand_specs)} {' '.join(cand_fields)} {' '.join(cand_skills)} {cand.semantic_text or ''}"
            ).strip()

            # 1. STREAM_COURSE
            if "STREAM_COURSE" in active_factors:
                stream_match = (
                    _is_match_or_contains(cand_course, internship_course)
                    or any(_is_match_or_contains(sp, internship_course) for sp in cand_specs)
                    or any(_is_match_or_contains(cand_course, isp) for isp in internship_specs)
                    or any(_is_match_or_contains(sp, isp) for sp in cand_specs for isp in internship_specs)
                )
                if stream_match:
                    param_pct = 100
                    label = "100% Stream Match"
                    detail = f"Academic stream alignment • Course: {internship_course or 'Relevant'}"
                elif _is_related_cluster(cand_bg_text, f"{internship_course} {internship_title}"):
                    param_pct = 50
                    label = "50% Allied Stream"
                    detail = f"Allied Academic Stream • {internship_course or 'Related Field'}"
                else:
                    param_pct = 0
                    label = "0% Stream Match"
                    detail = f"Cross-Discipline Domain • {internship_course or 'General Stream'}"

                factor_param_pcts["STREAM_COURSE"] = param_pct
                reason_details.append({
                    "type": "STREAM_MATCH",
                    "title": "Academic Stream Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("COURSE_MATCH")

            # 2. FIELD_DOMAIN
            if "FIELD_DOMAIN" in active_factors:
                field_match = (
                    _is_in_list(internship_field, cand_fields)
                    or _is_match_or_contains(cand_course, internship_field)
                    or any(_is_match_or_contains(sp, internship_field) for sp in cand_specs)
                )
                if field_match:
                    param_pct = 100
                    label = "100% Field Match"
                    detail = f"Core Functional Domain Fit • {internship_field or 'Key Field'}"
                elif internship_field and _is_match_or_contains(internship_field, cand_bg_text):
                    param_pct = 50
                    label = "50% Field Match"
                    detail = f"Allied Functional Role • {internship_field or 'Domain'}"
                else:
                    param_pct = 0
                    label = "0% Field Match"
                    detail = f"General Domain • {internship_field or 'Cross-functional'}"

                factor_param_pcts["FIELD_DOMAIN"] = param_pct
                reason_details.append({
                    "type": "FIELD_MATCH",
                    "title": "Functional Field Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("FIELD_MATCH")

            # 3. SKILLS_COMPETENCY
            if "SKILLS_COMPETENCY" in active_factors:
                matched_skills = []
                for cs in cand_skills:
                    if not cs:
                        continue
                    cs_str = str(cs).strip().lower()
                    if cs_str in internship_skill_set or any(cs_str in isk for isk in internship_skill_set):
                        matched_skills.append(str(cs).strip())
                    elif cs_str in internship_kw:
                        matched_skills.append(str(cs).strip())

                count = len(matched_skills)
                if count >= 3:
                    param_pct = 100
                    label = "100% Skills Match"
                    detail = f"Verified competencies ({count} skills): {', '.join(matched_skills[:4])}"
                elif count == 2:
                    param_pct = 67
                    label = "67% Skills Match"
                    detail = f"2 competencies verified: {', '.join(matched_skills)}"
                elif count == 1:
                    param_pct = 33
                    label = "33% Skills Match"
                    detail = f"1 competency verified: {matched_skills[0]}"
                else:
                    if _is_related_cluster(cand_bg_text, internship_bg_text):
                        param_pct = 25
                        label = "25% Foundational Fit"
                        detail = "Foundational competencies align with role context"
                    else:
                        param_pct = 0
                        label = "0% Skills Overlap"
                        detail = "No direct skill overlap found with role requirements"

                factor_param_pcts["SKILLS_COMPETENCY"] = param_pct
                reason_details.append({
                    "type": "SKILL_MATCH",
                    "title": "Key Skills Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if count > 0:
                    reasons.append("SKILL_MATCH")

            # 4. EDUCATION_LEVEL
            if "EDUCATION_LEVEL" in active_factors:
                req_lvl = _get_qualification_level(internship_qual)
                cand_lvl = _get_qualification_level(cand_qual)

                if req_lvl == 0 or not internship_qual or str(internship_qual).strip().lower() in ("any", "none", "all"):
                    param_pct = 100
                    label = "100% Education Match"
                    detail = f"Degree criteria satisfied • Required: Any • Candidate: {cand_qual or 'Eligible'}"
                elif cand_lvl >= req_lvl:
                    param_pct = 100
                    label = "100% Education Match"
                    detail = f"Requirement satisfied (100%) • Required: {internship_qual} • Candidate: {cand_qual or 'Qualified'}"
                elif cand_lvl == req_lvl - 1:
                    param_pct = 40
                    label = "Basic Qualification"
                    detail = f"Near requirement • Required: {internship_qual} • Candidate: {cand_qual or 'Basic'}"
                else:
                    param_pct = 0
                    label = "Below Requirement"
                    detail = f"Higher qualification required • Required: {internship_qual} • Candidate: {cand_qual or 'Not specified'}"

                factor_param_pcts["EDUCATION_LEVEL"] = param_pct
                reason_details.append({
                    "type": "QUALIFICATION_MATCH",
                    "title": "Education Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct >= 80:
                    reasons.append("QUALIFICATION_MATCH")

            # 5. SMART_AI_PROFILE
            if "SMART_AI_PROFILE" in active_factors:
                sem_score = 0.65
                cand_kw = set(re.findall(r"[a-z0-9]+", cand_bg_text.lower())) - stop_words
                if internship_vector is not None and self.semantic_scorer and hasattr(self.semantic_scorer, "_model"):
                    try:
                        import numpy as np
                        cand_vec = self.semantic_scorer._model.encode(cand_bg_text, normalize_embeddings=True)
                        dot_val = float(np.dot(cand_vec, internship_vector))
                        sem_score = max(0.0, min(1.0, (dot_val + 1.0) / 2.0))
                    except Exception:
                        sem_score = 0.65
                else:
                    intersection = cand_kw & internship_kw
                    if cand_kw and internship_kw:
                        overlap_ratio = len(intersection) / max(1, min(len(cand_kw), 10))
                        sem_score = min(0.95, max(0.40, 0.45 + (overlap_ratio * 0.50)))
                    else:
                        sem_score = 0.60

                param_pct = min(100, max(0, int(round(sem_score * 100))))
                factor_param_pcts["SMART_AI_PROFILE"] = param_pct
                reason_details.append({
                    "type": "SMART_PROFILE_MATCH",
                    "title": "AI Smart Fit",
                    "label": f"{param_pct}% AI Context Fit",
                    "matchPercentage": int(param_pct),
                    "detail": f"AI Contextual Fit: {param_pct}% semantic profile alignment",
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct >= 60:
                    reasons.append("SMART_PROFILE_MATCH")

            # 6. LOCATION_PROXIMITY
            if "LOCATION_PROXIMITY" in active_factors:
                state_match = (
                    cand.current_state_id and internship.state_id and cand.current_state_id == internship.state_id
                ) or _is_match_or_contains(cand_state, internship_state)

                dist_match = (
                    cand.current_district_id and internship.district_id and cand.current_district_id == internship.district_id
                ) or _is_match_or_contains(cand_district, internship_district)

                km_close = False
                if cand.latitude and cand.longitude and internship_lat and internship_lon:
                    try:
                        dist_km = _haversine_km(cand.latitude, cand.longitude, float(internship_lat), float(internship_lon))
                        if dist_km <= 25.0:
                            km_close = True
                    except Exception:
                        pass

                city_match = cand_city and internship_city and _is_match_or_contains(cand_city, internship_city)
                is_local = km_close or city_match

                loc_score = 0
                loc_parts = []
                if state_match:
                    loc_score += 33
                    loc_parts.append(f"State: {internship_state or 'Matched'} (33%)")
                if dist_match:
                    loc_score += 33
                    loc_parts.append(f"District: {internship_district or 'Matched'} (33%)")
                if is_local:
                    loc_score += 34
                    loc_parts.append("Local Proximity (34%)")

                if loc_score == 66:
                    loc_score = 67

                param_pct = min(100, loc_score)
                factor_param_pcts["LOCATION_PROXIMITY"] = param_pct

                if param_pct == 100:
                    label = "100% Location Match"
                    detail = f"Full Proximity: {' + '.join(loc_parts)} • {internship_district}, {internship_state}"
                elif param_pct == 67:
                    label = "67% Regional Match"
                    detail = f"Bifurcated: {' + '.join(loc_parts)} • {internship_district}, {internship_state}"
                elif param_pct == 33:
                    label = "33% State Match"
                    detail = f"Bifurcated: State Match ({internship_state}) (33%)"
                else:
                    label = "0% Location Match"
                    detail = f"Outside preferred region ({internship_state or 'Across India'})"

                reason_details.append({
                    "type": "LOCATION_MATCH",
                    "title": "Location Fit",
                    "label": label,
                    "matchPercentage": int(param_pct),
                    "detail": detail,
                    "contribution": f"{int(param_pct)}% Match",
                })
                if param_pct > 0:
                    reasons.append("LOCATION_MATCH")

            # Final Dynamic Normalized Score across Active Factors with HR Custom Weights
            total_active_weight = sum(weights.get(f, 10.0) for f in active_factors)
            if total_active_weight > 0:
                weighted_sum = sum(
                    weights.get(f, 10.0) * factor_param_pcts.get(f, 0)
                    for f in active_factors
                )
                final_pct = int(round(weighted_sum / total_active_weight))
            else:
                final_pct = 50

            final_pct = max(0, min(100, final_pct))

            cand_dict = cand.model_dump() if hasattr(cand, "model_dump") else dict(cand)
            cand_dict["matchScore"] = final_pct
            cand_dict["reasons"] = reasons
            cand_dict["matchReasonDetails"] = reason_details
            cand_dict["isAiRecommended"] = final_pct >= 60

            scored_candidates.append(cand_dict)

        # Sort descending: Highest match percentage first
        scored_candidates.sort(key=lambda it: (-it.get("matchScore", 0), str(it.get("candidate_id", ""))))

        # Assign AI Rank
        for rank_idx, it in enumerate(scored_candidates, start=1):
            it["aiRank"] = rank_idx

        total_elements = len(scored_candidates)
        total_pages = math.ceil(total_elements / size) if size > 0 else 1
        start_idx = page * size
        end_idx = start_idx + size
        paged_content = scored_candidates[start_idx:end_idx]

        return AppliedCandidateRankingResponse(
            content=paged_content,
            totalElements=total_elements,
            totalPages=total_pages,
            page=page,
            size=size,
            aiEnabled=True,
            activeFactors=list(active_factors),
            weightsUsed=weights,
        )
