from app.models.candidate_profile import CandidateProfile as CandidateModel
from app.models.internship import Internship
from app.services.ranking_adapter import (
    candidate_to_ranking_profile,
    internship_to_ranking_profile,
)


def test_candidate_location_fields_are_mapped() -> None:
    candidate = CandidateModel(
        source_candidate_id="candidate-1",
        education_data={},
        skills_data=["Python"],
        preferences_data={
            "current_state": "Uttar Pradesh",
            "district": "Auraiya",
        },
        profile_text="Python developer",
    )

    profile = candidate_to_ranking_profile(candidate)

    assert profile.preferred_state == "Uttar Pradesh"
    assert profile.preferred_district == "Auraiya"
    assert profile.preferred_locations == ["Auraiya", "Uttar Pradesh"]


def test_internship_location_fields_are_mapped() -> None:
    internship = Internship(
        source_internship_id="internship-1",
        title="Software Intern",
        eligibility_data={"course": "ANY"},
        skills_data=["Python"],
        location_data={
            "state": "Uttar Pradesh",
            "district": "Auraiya",
            "camp_state": "Bihar",
            "camp_district": "Patna",
        },
        description="Software development internship",
        is_active=True,
    )

    profile = internship_to_ranking_profile(internship)

    assert profile.state == "Uttar Pradesh"
    assert profile.district == "Auraiya"
    assert profile.camp_state == "Bihar"
    assert profile.camp_district == "Patna"
    assert profile.locations == [
        "Auraiya",
        "Uttar Pradesh",
        "Patna",
        "Bihar",
    ]


def test_missing_candidate_location_fields_are_safe() -> None:
    candidate = CandidateModel(
        source_candidate_id="candidate-no-location",
        education_data={},
        skills_data=[],
        preferences_data={},
    )

    profile = candidate_to_ranking_profile(candidate)

    assert profile.preferred_state is None
    assert profile.preferred_district is None
    assert profile.preferred_locations == []


def test_missing_internship_location_fields_are_safe() -> None:
    internship = Internship(
        source_internship_id="internship-no-location",
        title="General Internship",
        eligibility_data={},
        skills_data=[],
        location_data={},
        is_active=True,
    )

    profile = internship_to_ranking_profile(internship)

    assert profile.state is None
    assert profile.district is None
    assert profile.camp_state is None
    assert profile.camp_district is None
    assert profile.locations == []
