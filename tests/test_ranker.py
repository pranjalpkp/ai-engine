from app.recommendation.ranker import HybridRanker
from app.recommendation.semantic import DisabledSemanticScorer
from app.schemas.recommendations import CandidateProfile, InternshipProfile


def make_ranker() -> HybridRanker:
    return HybridRanker(0.65, 0.35, DisabledSemanticScorer())


def test_exact_skill_match_ranks_above_no_skill_match() -> None:
    candidate = CandidateProfile(
        candidate_id="candidate-1",
        skills=["Java", "Spring Boot", "PostgreSQL"],
        qualification="Graduation",
    )
    internships = [
        InternshipProfile(
            internship_id="a",
            title="Backend Developer",
            status="Published",
            skills=["Java", "Spring Boot"],
            qualification="Graduation",
        ),
        InternshipProfile(
            internship_id="b",
            title="Graphic Design",
            status="Published",
            skills=["Photoshop", "Illustrator"],
            qualification="Graduation",
        ),
    ]
    results = make_ranker().rank(candidate, internships, top_k=10)
    assert [item.internship_id for item in results] == ["a", "b"]
    assert "SKILL_MATCH" in results[0].reasons


def test_ineligible_and_closed_internships_are_excluded() -> None:
    candidate = CandidateProfile(candidate_id="candidate-1", skills=["Python"])
    internships = [
        InternshipProfile(
            internship_id="closed",
            title="Python internship",
            status="Closed",
            skills=["Python"],
            eligibility_status="eligible",
        ),
        InternshipProfile(
            internship_id="ineligible",
            title="Python internship",
            status="Published",
            skills=["Python"],
            eligibility_status="ineligible",
        ),
        InternshipProfile(
            internship_id="unknown",
            title="Python internship",
            status="Published",
            skills=["Python"],
            eligibility_status="unknown",
        ),
    ]
    results = make_ranker().rank(candidate, internships, top_k=10)
    assert [item.internship_id for item in results] == ["unknown"]
    assert "ELIGIBILITY_NOT_VERIFIED" in results[0].reasons


def test_empty_candidate_data_does_not_crash() -> None:
    candidate = CandidateProfile(candidate_id="candidate-1")
    internship = InternshipProfile(
        internship_id="internship-1",
        title="General internship",
        status="Published",
    )
    results = make_ranker().rank(candidate, [internship], top_k=5)
    assert len(results) == 1
    assert results[0].structured_score == 0.0


def test_tie_break_is_deterministic() -> None:
    candidate = CandidateProfile(candidate_id="candidate-1")
    internships = [
        InternshipProfile(internship_id="z", status="Published"),
        InternshipProfile(internship_id="a", status="Published"),
    ]
    results = make_ranker().rank(candidate, internships, top_k=5)
    assert [item.internship_id for item in results] == ["a", "z"]


def test_skill_matching_normalizes_case_and_whitespace() -> None:
    from app.recommendation.ranker import overlap_score

    score = overlap_score(
        ["Communication   Skills", "Problem Solving"],
        ["communication skills", "  PROBLEM   SOLVING  "],
    )

    assert score == 1.0


def test_skill_matching_does_not_merge_distinct_technical_skills() -> None:
    from app.recommendation.ranker import overlap_score

    assert overlap_score(["C++"], ["C#"]) == 0.0


def test_skill_matching_handles_known_missing_space_variant() -> None:
    from app.recommendation.ranker import overlap_score

    score = overlap_score(
        ["Electronic Mechanic"],
        ["ElectronicMechanic"],
    )

    assert score == 1.0


def test_district_match_wins_when_scores_are_equal() -> None:
    candidate = CandidateProfile(
        candidate_id="candidate-1",
        preferred_state="Uttar Pradesh",
        preferred_district="Auraiya",
    )
    internships = [
        InternshipProfile(
            internship_id="a-other-district",
            status="Published",
            state="Uttar Pradesh",
            district="Lucknow",
        ),
        InternshipProfile(
            internship_id="z-same-district",
            status="Published",
            state="Uttar Pradesh",
            district="Auraiya",
        ),
    ]

    results = make_ranker().rank(candidate, internships, top_k=10)

    assert [item.internship_id for item in results] == [
        "z-same-district",
        "a-other-district",
    ]
    assert results[0].final_score == results[1].final_score


def test_state_match_wins_over_no_location_match_when_scores_are_equal() -> None:
    candidate = CandidateProfile(
        candidate_id="candidate-1",
        preferred_state="Uttar Pradesh",
    )
    internships = [
        InternshipProfile(
            internship_id="a-other-state",
            status="Published",
            state="Tamil Nadu",
        ),
        InternshipProfile(
            internship_id="z-same-state",
            status="Published",
            state="Uttar Pradesh",
        ),
    ]

    results = make_ranker().rank(candidate, internships, top_k=10)

    assert [item.internship_id for item in results] == [
        "z-same-state",
        "a-other-state",
    ]
    assert results[0].final_score == results[1].final_score


def test_location_does_not_exclude_other_states() -> None:
    candidate = CandidateProfile(
        candidate_id="candidate-1",
        preferred_state="Uttar Pradesh",
    )
    internship = InternshipProfile(
        internship_id="other-state",
        status="Published",
        state="Tamil Nadu",
    )

    results = make_ranker().rank(candidate, [internship], top_k=10)

    assert len(results) == 1
    assert results[0].internship_id == "other-state"


def test_missing_location_data_is_safe() -> None:
    candidate = CandidateProfile(candidate_id="candidate-1")
    internship = InternshipProfile(
        internship_id="no-location",
        status="Published",
    )

    results = make_ranker().rank(candidate, [internship], top_k=10)

    assert len(results) == 1
    assert results[0].final_score == 0.0


def test_location_does_not_change_scores() -> None:
    candidate = CandidateProfile(
        candidate_id="candidate-1",
        skills=["Python"],
        preferred_state="Uttar Pradesh",
        preferred_district="Auraiya",
    )
    with_location = InternshipProfile(
        internship_id="with-location",
        status="Published",
        skills=["Python"],
        state="Uttar Pradesh",
        district="Auraiya",
    )
    without_location = InternshipProfile(
        internship_id="without-location",
        status="Published",
        skills=["Python"],
    )

    ranker = make_ranker()
    first = ranker.rank(candidate, [with_location], top_k=1)[0]
    second = ranker.rank(candidate, [without_location], top_k=1)[0]

    assert first.structured_score == second.structured_score
    assert first.semantic_score == second.semantic_score
    assert first.final_score == second.final_score


def test_course_any_does_not_create_a_course_match_bonus() -> None:
    candidate = CandidateProfile(
        candidate_id="candidate-any-1",
        course="BCA",
    )
    any_course = InternshipProfile(
        internship_id="internship-any",
        status="Published",
        course="ANY",
    )
    no_course_requirement = InternshipProfile(
        internship_id="internship-no-course",
        status="Published",
    )

    ranker = make_ranker()
    any_result = ranker.rank(candidate, [any_course], top_k=1)[0]
    baseline_result = ranker.rank(
        candidate, [no_course_requirement], top_k=1
    )[0]

    assert any_result.structured_score == baseline_result.structured_score
    assert any_result.final_score == baseline_result.final_score
    assert "COURSE_MATCH" not in any_result.reasons


def test_course_any_does_not_penalize_a_candidate_with_unknown_course() -> None:
    candidate = CandidateProfile(candidate_id="candidate-any-2")
    internship = InternshipProfile(
        internship_id="internship-any",
        status="Published",
        course="ANY",
    )

    result = make_ranker().rank(candidate, [internship], top_k=1)[0]

    assert result.structured_score == 0.0
    assert result.final_score == 0.0
    assert "COURSE_MATCH" not in result.reasons


def test_skill_matching_avoids_dilution_on_verbose_internship_skills() -> None:
    from app.recommendation.ranker import overlap_score

    candidate = ["Python", "SQL", "Git"]
    verbose_internship = [
        "Python",
        "SQL",
        "Git",
        "Docker",
        "Kubernetes",
        "Cloud Architecture",
        "Microservices",
        "Agile Methodology",
    ]
    # Matching 3 core skills out of 8 verbose skills/learning areas should be 1.0 (100%), not 3/8 (37.5%)
    assert overlap_score(candidate, verbose_internship) == 1.0

    # Matching 2 core skills should be 2/3 (~0.667), not diluted to 2/8 (25%)
    assert round(overlap_score(["Python", "SQL"], verbose_internship), 4) == round(2 / 3, 4)


def test_skill_matching_handles_comma_separated_and_numbered_items() -> None:
    from app.recommendation.ranker import overlap_score

    internship = ["1. Analytical Skills, 2. Communication Skills, 3. Technical Skills"]
    candidate = ["Communication Skills"]

    score = overlap_score(candidate, internship)
    assert round(score, 4) == round(1 / 3, 4)


def test_skill_matching_handles_unsplit_comma_string() -> None:
    from app.recommendation.ranker import overlap_score

    internship = ["Sales and Marketing, Channel Management, Marketing"]
    candidate = ["Marketing"]

    assert overlap_score(candidate, internship) > 0.0
