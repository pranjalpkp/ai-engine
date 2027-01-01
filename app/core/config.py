from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "PMIS AI Internship Recommendation Engine"
    app_env: str = "local"
    log_level: str = "INFO"
    api_prefix: str = "/internal/v1"
    root_path: str = "/ai-engine"
    service_token: str = ""

    @field_validator("root_path", mode="before")
    @classmethod
    def normalize_root_path(cls, value: str | None) -> str:
        """Normalize ASGI root_path so empty/root values become '' and prefixes start with '/' without trailing '/'."""
        if not value:
            return ""
        cleaned = value.strip().rstrip("/")
        if not cleaned:
            return ""
        if not cleaned.startswith("/"):
            cleaned = f"/{cleaned}"
        return cleaned

    pmis_base_url: str = ""
    pmis_bearer_token: str = ""
    pmis_candidate_info_path: str = "/recommendations/getCandidateInfo"
    pmis_internship_details_path: str = "/recommendations/getInternshipDetails"
    request_timeout_seconds: float = Field(default=15.0, gt=0, le=120)

    semantic_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    semantic_enabled: bool = False
    structured_weight: float = Field(default=0.65, ge=0, le=1)
    semantic_weight: float = Field(default=0.35, ge=0, le=1)
    max_recommendations: int = Field(default=20, ge=1, le=100)
    
        # Recommendation database
    database_url: str = Field(
        default="",
        repr=False,
    )
    database_pool_size: int = Field(default=10, ge=1, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=50)
    database_pool_timeout_seconds: int = Field(
        default=30, ge=1, le=120
    )
    database_pool_recycle_seconds: int = Field(
        default=1800, ge=60
    )

    @property
    def weights_are_valid(self) -> bool:
        return abs(self.structured_weight + self.semantic_weight - 1.0) < 1e-9


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.weights_are_valid:
        raise ValueError("STRUCTURED_WEIGHT + SEMANTIC_WEIGHT must equal 1.0")
    return settings
