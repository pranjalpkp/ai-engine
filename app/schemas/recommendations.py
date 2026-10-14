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
