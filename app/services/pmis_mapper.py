from typing import Any
import re


class PMISMappingError(ValueError):
    """Raised when a PMIS response cannot be mapped safely."""


def _text(value: Any) -> str:
    """Convert a non-empty value to trimmed text."""
    if value is None:
        return ""
    return str(value).strip()


def _list(value: Any) -> list:
    """Normalize a source array without splitting strings into characters."""
    if value is None:
        return []

    if isinstance(value, (list, tuple)):
        return [item for item in value if item is not None]

    return [value]


def _normalize_candidate_skills(value: Any) -> list[str]:
    """Split numbered skill entries while preserving multi-word names."""
    normalized = []

    for item in _list(value):
        text = _text(item).strip().strip("\\\"' ")
        if not text:
            continue

        # Split entries such as:
        # "1. Communication Skills  2. Problem Solving"
        parts = re.split(r"(?:^|\s+)\d+\.\s*", text)

        for part in parts:
            skill = part.strip().strip("\\\"' ")
            if skill:
                normalized.append(skill)

    return list(dict.fromkeys(normalized))



def _profile_text(sections: dict[str, Any]) -> str:
    """Build searchable text from non-empty profile attributes."""
    parts = []

    for value in sections.values():
        if isinstance(value, list):
            parts.extend(
                str(item).strip()
                for item in value
                if item is not None and str(item).strip()
            )
        elif value is not None and str(value).strip():
            parts.append(str(value).strip())

    return " ".join(parts)


def map_candidate_response(
    data: dict[str, Any],
    *,
    requested_user_id: int,
) -> dict[str, Any]:
    """Map a PMIS candidate response to CandidateRepository.upsert()."""

    if not isinstance(data, dict):
        raise PMISMappingError("Candidate response must be an object")

    source_user_id = data.get("user_id")

    if source_user_id is None:
        raise PMISMappingError(
            "Candidate response is missing user_id"
        )

    # Do not accept a response belonging to another user.
    if _text(source_user_id) != str(requested_user_id):
        raise PMISMappingError(
            "Candidate response user_id does not match the requested user"
        )

    skills = _normalize_candidate_skills(data.get("skills"))

    preferences = {
        "current_state": data.get("current_state"),
        "district": data.get("districtname"),
        "current_pincode": data.get("current_pincode"),
        "languages_known": _list(data.get("languages_known")),
        "internship_experience": data.get("internship_experience"),
        "certifications": data.get("certification"),
        "extra_curricular_activities": data.get(
            "extra_curricular_activities"
        ),
        "other_details": data.get("other_details"),
    }

    # Remove absent values instead of storing unnecessary null entries.
    preferences = {
        key: value
        for key, value in preferences.items()
        if value is not None
    }

    searchable_fields = {
        "skills": skills,
        "state": preferences.get("current_state"),
        "district": preferences.get("district"),
        "languages": preferences.get("languages_known"),
        "experience": preferences.get("internship_experience"),
        "certifications": preferences.get("certifications"),
        "activities": preferences.get("extra_curricular_activities"),
        "other_details": preferences.get("other_details"),
    }

    return {
        "source_candidate_id": str(source_user_id),
        # The current PMIS endpoint does not expose a confirmed education
        # qualification/course mapping, so do not invent one.
        "education_data": {},
        "skills_data": skills,
        "preferences_data": preferences,
        "profile_text": _profile_text(searchable_fields),
    }


def map_internship_response(
    data: dict[str, Any],
) -> dict[str, Any]:
    """Map one PMIS internship item to InternshipRepository.upsert()."""

    if not isinstance(data, dict):
        raise PMISMappingError("Internship item must be an object")

    source_id = data.get("internship_id")
    title = _text(data.get("title"))
    source_status = _text(data.get("status"))

    if source_id is None or not _text(source_id):
        raise PMISMappingError(
            "Internship item is missing internship_id"
        )

    if not title:
        raise PMISMappingError("Internship item is missing title")

    # The PMIS query promises published records. Fail closed if that
    # contract changes, rather than silently activating unknown records.
    if source_status.casefold() != "published":
        raise PMISMappingError(
            "Internship status must be Published"
        )

    skills = list(
        dict.fromkeys(
            str(item).strip()
            for item in (
                _list(data.get("prefered_skills"))
                + _list(data.get("keywords"))
                + _list(data.get("skills_acquired"))
                + _list(data.get("expected_learning_areas"))
            )
            if str(item).strip()
        )
    )

    eligibility = {
        "course": data.get("course"),
        "specialization": data.get("specialization"),
        "education_description": data.get("education_description"),
        "preferred_gender": data.get("preferred_gender"),
        "special_requirements": data.get("special_requirements"),
        "is_disabled": data.get("is_disabled"),
        "certifications": _list(data.get("certifications")),
    }

    eligibility = {
        key: value
        for key, value in eligibility.items()
        if value is not None
    }

    location = {
        "state": data.get("state_name"),
        "district": data.get("districtname"),
        "address": data.get("internship_address1"),
        "block": data.get("internship_block"),
        "pincode": data.get("internship_pincode"),
        "village": data.get("internship_village"),
        "camp_name": data.get("camp_name"),
        "camp_state": data.get("camp_state_name"),
        "camp_district": data.get("camp_district"),
        "camp_address": data.get("camp_address1"),
        "mode": data.get("mode_of_internship"),
    }

    location = {
        key: value
        for key, value in location.items()
        if value is not None
    }

    description = _profile_text({
        "internship_description": data.get("internship_description"),
        "education_description": data.get("education_description"),
        "key_responsibilities": data.get("key_responsibilities"),
        "expected_learning_areas": data.get("expected_learning_areas"),
        "skills_acquired": data.get("skills_acquired"),
    })

    return {
        "source_internship_id": str(source_id),
        "title": title,
        "organization_name": data.get("company_name"),
        "eligibility_data": eligibility,
        "skills_data": skills,
        "location_data": location,
        "description": description or None,
        "is_active": True,
    }