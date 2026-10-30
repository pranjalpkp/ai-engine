from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


EligibilityStatus = Literal["eligible", "ineligible", "unknown"]


class CandidateProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(min_length=1, max_length=128)
    skills: list[str] = Field(default_factory=list, max_length=500)
    qualification: str | None = Field(default=None, max_length=200)
    course: str | None = Field(default=None, max_length=200)
    specializations: list[str] = Field(default_factory=list, max_length=100)
    fields: list[str] = Field(default_factory=list, max_length=100)
    sectors: list[str] = Field(default_factory=list, max_length=100)
    preferred_locations: list[str] = Field(default_factory=list, max_length=100)
    preferred_state: str | None = Field(default=None, max_length=200)
    preferred_district: str | None = Field(default=None, max_length=200)
    semantic_text: str = Field(default="", max_length=12000)


class InternshipProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    internship_id: str = Field(min_length=1, max_length=128)
    title: str = Field(default="", max_length=500)
    skills: list[str] = Field(default_factory=list, max_length=500)
    qualification: str | None = Field(default=None, max_length=200)
    course: str | None = Field(default=None, max_length=200)
    specializations: list[str] = Field(default_factory=list, max_length=100)
    fields: list[str] = Field(default_factory=list, max_length=100)
    sectors: list[str] = Field(default_factory=list, max_length=100)
    locations: list[str] = Field(default_factory=list, max_length=100)
    state: str | None = Field(default=None, max_length=200)
    district: str | None = Field(default=None, max_length=200)
    camp_state: str | None = Field(default=None, max_length=200)
    camp_district: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=12000)
    status: str = Field(default="unknown", max_length=100)
    eligibility_status: EligibilityStatus = "unknown"


class RankRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate: CandidateProfile
    internships: list[InternshipProfile] = Field(min_length=1, max_length=5000)
    top_k: int = Field(default=10, ge=1, le=100)

    @field_validator("internships")
    @classmethod
    def unique_internship_ids(
        cls, internships: list[InternshipProfile]
    ) -> list[InternshipProfile]:
        ids = [item.internship_id for item in internships]
        if len(ids) != len(set(ids)):
            raise ValueError("internship_id values must be unique within a request")
        return internships


class RecommendationItem(BaseModel):
    internship_id: str
    rank: int
    structured_score: float
    semantic_score: float
    final_score: float
    eligibility_status: EligibilityStatus
    reasons: list[str]
    score_version: str


class RankResponse(BaseModel):
    candidate_id: str
    recommendations: list[RecommendationItem]
    ranking_version: str
    semantic_enabled: bool


class CandidateProfilePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidate_id: str = "guest_user"
    course: str | None = None
    course_id: int | None = None
    specialization: str | None = None
    specialization_id: int | None = None
    specializations: list[str] = Field(default_factory=list)
    qualification: str | None = None
    education_id: int | None = None
    skills: list[str] = Field(default_factory=list)
    skill_ids: list[int] = Field(default_factory=list)
    fields: list[str] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    current_state: str | None = None
    current_state_id: int | None = None
    current_district: str | None = None
    current_district_id: int | None = None
    city: str | None = None
    current_pincode: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    semantic_text: str = ""


class CandidateRecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidate: CandidateProfilePayload
    active_factors: list[str] = Field(
        default_factory=lambda: [
            "STREAM_COURSE",
            "FIELD_DOMAIN",
            "SKILLS_COMPETENCY",
            "EDUCATION_LEVEL",
            "SMART_AI_PROFILE",
            "LOCATION_PROXIMITY",
        ]
    )
    filters: dict = Field(default_factory=dict)
    pagination: dict = Field(default_factory=lambda: {"page": 0, "size": 12})


class CandidateRecommendationResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: list[dict]
    totalElements: int
    totalPages: int
    page: int
    size: int
    aiEnabled: bool = True
    activeFactors: list[str] = Field(default_factory=list)


class InternshipProfilePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    internship_id: str | int = ""
    title: str = ""
    skills: list[str] = Field(default_factory=list)
    skill_ids: list[int] = Field(default_factory=list)
    qualification: str | None = None
    education_id: int | None = None
    course: str | None = None
    course_id: int | None = None
    specialization: str | None = None
    specialization_id: int | None = None
    specializations: list[str] = Field(default_factory=list)
    field: str | None = None
    field_id: int | None = None
    fields: list[str] = Field(default_factory=list)
    state: str | None = None
    state_id: int | None = None
    district: str | None = None
    district_id: int | None = None
    city: str | None = None
    pincode: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    description: str = ""
    mode_of_internship: str | None = None


class AppliedCandidateRankingRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    internship: InternshipProfilePayload
    candidates: list[CandidateProfilePayload] = Field(default_factory=list)
    weights: dict[str, float] | None = None
    active_factors: list[str] = Field(
        default_factory=lambda: [
            "STREAM_COURSE",
            "FIELD_DOMAIN",
            "SKILLS_COMPETENCY",
            "EDUCATION_LEVEL",
            "SMART_AI_PROFILE",
            "LOCATION_PROXIMITY",
        ]
    )
    filters: dict = Field(default_factory=dict)
    pagination: dict = Field(default_factory=lambda: {"page": 0, "size": 10})


class AppliedCandidateRankingResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: list[dict]
    totalElements: int
    totalPages: int
    page: int
    size: int
    aiEnabled: bool = True
    activeFactors: list[str] = Field(default_factory=list)
    weightsUsed: dict[str, float] = Field(default_factory=dict)

