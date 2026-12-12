"""Application configuration loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]

FIXED_USER_EMAIL = "student@confiroute.org"
FIXED_REVIEWER_EMAIL = "reviewer@confiroute.org"
FIXED_ADMIN_EMAIL = "admin@confiroute.org"
FIXED_PRIVILEGED_EMAILS = frozenset({FIXED_REVIEWER_EMAIL, FIXED_ADMIN_EMAIL})
FIXED_SYSTEM_EMAILS = frozenset({FIXED_USER_EMAIL, FIXED_REVIEWER_EMAIL, FIXED_ADMIN_EMAIL})


class Settings(BaseSettings):
    """Server-side application settings for ConfiRoute."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'confiroute.db').as_posix()}"
    APP_ENV: str = "development"
    JWT_SECRET_KEY: str = "dev-only-insecure-change-me-in-env"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    FRONTEND_ORIGIN: str = "http://localhost:5173"

    HIGH_CONFIDENCE_THRESHOLD: float = 0.80
    LOW_CONFIDENCE_THRESHOLD: float = 0.50
    TIER2_ACCEPT_THRESHOLD: float = 0.80

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    ENABLE_EXTERNAL_AI: bool = False

    ARTIFACTS_DIR: str = str(PROJECT_ROOT / "artifacts")
    ARTIFACTS_BASE_URL: str = ""
    ARTIFACTS_AUTH_TOKEN: str = ""
    REPORTS_DIR: str = str(PROJECT_ROOT / "reports")
    DATA_DIR: str = str(PROJECT_ROOT / "data")

    REQUEST_TIMEOUT_SECONDS: int = 15
    RATE_LIMIT_PER_MINUTE: int = 60

    # Optional startup provisioning credentials (used idempotently on server boot)
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""
    ADMIN_NAME: str = "ConfiRoute Administrator"
    REVIEWER_EMAIL: str = ""
    REVIEWER_PASSWORD: str = ""
    REVIEWER_NAME: str = "Clinical Reviewer"
    PROVISION_ADMIN_EMAIL: str = ""
    PROVISION_ADMIN_PASSWORD: str = ""
    PROVISION_REVIEWER_EMAIL: str = ""
    PROVISION_REVIEWER_PASSWORD: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
