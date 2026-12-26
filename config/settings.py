"""
Application settings loaded from environment.
Rails equivalent: config/application.rb + config/database.yml + env vars.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """All configuration from environment. Loaded via get_settings()."""

    model_config = SettingsConfigDict(
        env_file=str(_ENV_PATH),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # App
    APP_NAME: str = "Niyam0"
    APP_ENV: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me-in-production"

    # Logging (see config/logging_setup.py)
    LOG_LEVEL: str = "INFO"
    LOG_COLOR: bool = True
    LOG_COLOR_WORKER: bool = True
    LOG_SQL: bool = True

    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/myapp"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # JWT
    JWT_SECRET_KEY: str = "jwt-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # API rate limiting (Redis sliding window per user or IP)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 100
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_REDIS_URL: str = ""  # empty -> REDIS_URL
    RATE_LIMIT_FAIL_OPEN: bool = True  # Redis down: allow traffic (True) or 429 (False)
    TRUST_PROXY_HEADERS: bool = False  # True only behind your own reverse proxy that sets X-Forwarded-For

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/2"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Chaukas Deps. Optional token only raises GitHub's rate limit (60/hour without it).
    GITHUB_TOKEN: str = ""
    # Encrypts stored GitHub tokens. Required in production; development falls back to SECRET_KEY.
    TOKEN_ENCRYPTION_KEY: str = ""

    # Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    @model_validator(mode="after")
    def _no_placeholder_secrets_in_production(self) -> "Settings":
        if self.APP_ENV != "production":
            return self
        weak = [
            name for name in ("SECRET_KEY", "JWT_SECRET_KEY", "TOKEN_ENCRYPTION_KEY")
            if len(getattr(self, name)) < 32 or "change-me" in getattr(self, name)
        ]
        if weak:
            raise ValueError(f"Set a random value of at least 32 characters for: {', '.join(weak)}")
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance."""
    return Settings()
