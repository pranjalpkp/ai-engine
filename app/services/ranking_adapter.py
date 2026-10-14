from typing import Any

from app.models import CandidateProfile as CandidateModel
from app.models import Internship
from app.schemas.recommendations import (
    CandidateProfile as CandidateInput,
    InternshipProfile as InternshipInput,
)


def _text(value: Any) -> str | None:
    if value is None:
        return None

    result = str(value).strip()
    return result or None


def _values(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        value = [value]

    if not isinstance(value, (list, tuple, set)):
        return []

    return list(dict.fromkeys(
        text
        for item in value
        if (text := _text(item)) is not None
    ))


def _first_text(data: dict, *keys: str) -> str | None:
    for key in keys:
        value = _text(data.get(key))
        if value:
            return value
    return None


def candidate_to_ranking_profile(
    candidate: CandidateModel,
) -> CandidateInput:
    education = candidate.education_data or {}
    preferences = candidate.preferences_data or {}

    return CandidateInput(
        candidate_id=candidate.source_candidate_id,
        skills=_values(candidate.skills_data),
        qualification=_first_text(
            education, "qualification", "highest_qualification"
        ),
        course=_first_text(education, "course", "course_name"),
        specializations=_values(
            education.get("specializations")
            or education.get("specialization")
        ),
        fields=_values(education.get("fields")),
        sectors=_values(preferences.get("sectors")),
        preferred_locations=_values([
            preferences.get("district"),
            preferences.get("current_state"),
        ]),
        semantic_text=candidate.profile_text or "",
        preferred_state=_first_text(preferences, "current_state"),
        preferred_district=_first_text(preferences, "district", "districtname"),
    )


def internship_to_ranking_profile(
    internship: Internship,
) -> InternshipInput:
    eligibility = internship.eligibility_data or {}
    location = internship.location_data or {}

    return InternshipInput(
        internship_id=internship.source_internship_id,
        title=internship.title or "",
        skills=_values(internship.skills_data),
        qualification=_first_text(
            eligibility,
            "qualification",
            "required_qualification",
        ),
        course=_first_text(eligibility, "course", "course_name"),
        specializations=_values(
            eligibility.get("specializations")
            or eligibility.get("specialization")
        ),
        fields=_values(eligibility.get("fields")),
        sectors=_values(eligibility.get("sectors")),
        locations=_values([
            location.get("district"),
            location.get("state"),
            location.get("camp_district"),
            location.get("camp_state"),
        ]),
        description=internship.description or "",
        status="published" if internship.is_active else "inactive",
        eligibility_status="unknown",
        state=_first_text(location, "state"),
        district=_first_text(location, "district"),
        camp_state=_first_text(location, "camp_state"),
        camp_district=_first_text(location, "camp_district"),
    )
