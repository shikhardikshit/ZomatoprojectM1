"""All tunable settings, loaded from the environment or a .env file."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolved from this file, so the app works from any current folder.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESTAURANTS_PATH = PROCESSED_DIR / "restaurants.parquet"
QUALITY_REPORT_PATH = PROCESSED_DIR / "quality_report.json"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_effort: Literal["low", "medium", "high"] = "low"
    llm_timeout_seconds: float = Field(30.0, gt=0)
    candidate_limit: int = Field(20, gt=0)
    result_count: int = Field(5, gt=0)
    session_request_limit: int = Field(10, ge=0)  # LLM requests per browser session
    min_matches: int = Field(5, gt=0)
    budget_low_max: int = Field(400, gt=0)
    budget_medium_max: int = Field(1000, gt=0)
    dataset_revision: str = Field(
        "5738e9eda2fad49ad51c6e0ed26e761d9b947133", pattern=r"^[0-9a-f]{40}$"
    )

    @model_validator(mode="after")
    def check_limits(self) -> "Settings":
        if self.budget_low_max >= self.budget_medium_max:
            raise ValueError("BUDGET_LOW_MAX must be below BUDGET_MEDIUM_MAX")
        if self.result_count > self.candidate_limit:
            raise ValueError("RESULT_COUNT must not be above CANDIDATE_LIMIT")
        return self


def get_settings() -> Settings:
    return Settings()
