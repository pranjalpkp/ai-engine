import pytest

from app.services.pmis_mapper import (
    PMISMappingError,
    map_candidate_response,
    map_internship_response,
)


def test_map_candidate_response():
    result = map_candidate_response(
        {
            "user_id": 1303255,
            "skills": ["Python", "SQL"],
            "current_state": "Bihar",
            "districtname": "Patna",
            "languages_known": ["Hindi", "English"],
            "internship_experience": "None",
        },
        requested_user_id=1303255,
    )

    assert result["source_candidate_id"] == "1303255"
    assert result["skills_data"] == ["Python", "SQL"]
    assert result["preferences_data"]["current_state"] == "Bihar"
    assert result["preferences_data"]["district"] == "Patna"
    assert "Python" in result["profile_text"]


def test_candidate_mapping_rejects_missing_user_id():
    with pytest.raises(PMISMappingError, match="missing user_id"):
        map_candidate_response({}, requested_user_id=1303255)


def test_candidate_mapping_rejects_mismatched_user_id():
    with pytest.raises(PMISMappingError, match="does not match"):
        map_candidate_response(
            {"user_id": 999},
            requested_user_id=1303255,
        )


def test_candidate_mapping_splits_numbered_skill_text():
    result = map_candidate_response(
        {
            "user_id": 1303255,
            "skills": [
                '"1. Communication Skills'
                '                          2. Problem Solving"',
                "1. Ability to speak local language",
            ],
        },
        requested_user_id=1303255,
    )

    assert result["skills_data"] == [
        "Communication Skills",
        "Problem Solving",
        "Ability to speak local language",
    ]


def test_candidate_mapping_removes_duplicate_skills():
    result = map_candidate_response(
        {
            "user_id": 1303255,
            "skills": ["Python", "Python", "SQL"],
        },
        requested_user_id=1303255,
    )

    assert result["skills_data"] == ["Python", "SQL"]


def test_map_internship_response():
    result = map_internship_response(
        {
            "internship_id": 501,
            "title": "Python Developer Intern",
            "company_name": "Example Company",
            "status": "Published",
            "prefered_skills": ["Python"],
            "keywords": ["Backend"],
            "skills_acquired": ["REST APIs"],
            "course": "Computer Science",
            "specialization": "Software Engineering",
            "state_name": "Bihar",
            "districtname": "Patna",
            "internship_description": "Build backend applications",
        }
    )

    assert result["source_internship_id"] == "501"
    assert result["title"] == "Python Developer Intern"
    assert result["organization_name"] == "Example Company"
    assert result["skills_data"] == ["Python", "Backend", "REST APIs"]
    assert result["eligibility_data"]["course"] == "Computer Science"
    assert result["location_data"]["state"] == "Bihar"
    assert "backend applications" in result["description"].lower()
    assert result["is_active"] is True


def test_internship_mapping_rejects_missing_id():
    with pytest.raises(PMISMappingError, match="missing internship_id"):
        map_internship_response(
            {"title": "Python Intern", "status": "Published"}
        )


def test_internship_mapping_rejects_missing_title():
    with pytest.raises(PMISMappingError, match="missing title"):
        map_internship_response(
            {"internship_id": 501, "status": "Published"}
        )


def test_internship_mapping_rejects_non_published_status():
    with pytest.raises(PMISMappingError, match="must be Published"):
        map_internship_response(
            {
                "internship_id": 501,
                "title": "Python Intern",
                "status": "Draft",
            }
        )
