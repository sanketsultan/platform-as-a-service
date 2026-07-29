"""
Application configuration and settings management.

Uses pydantic-settings to load configuration from environment variables
and .env files. Settings are validated at startup — the app won't start
with invalid configuration.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnvironment(StrEnum):
    """Application environment."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


class Settings(BaseSettings):
    """
    Application settings.

    Loaded from environment variables and .env file.
    Environment variables take precedence over .env values.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "platform-as-a-service"
    app_env: AppEnvironment = AppEnvironment.DEVELOPMENT
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # --- Database ---
    database_url: str = "postgresql+asyncpg://platform:platform@localhost:5432/platform"
    database_pool_size: int = 20
    database_max_overflow: int = 10

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- Authentication / JWT ---
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30

    # --- API ---
    api_v1_prefix: str = "/api/v1"
    api_rate_limit_per_minute: int = 100

    # --- Observability ---
    otel_service_name: str = "platform-as-a-service"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    log_level: str = "INFO"
    log_format: str = "json"  # json | text

    # --- Provisioners ---
    terraform_binary: str = "/usr/local/bin/terraform"
    terraform_working_dir: str = "/tmp/terraform-workspaces"

    # --- Policy Engine ---
    opa_endpoint: str = "http://localhost:8181"
    policy_strict_mode: bool = True

    # --- Cost Controls ---
    default_ttl_hours_non_prod: int = 72
    budget_alert_thresholds: str = "50,80,100"

    @property
    def is_development(self) -> bool:
        return self.app_env == AppEnvironment.DEVELOPMENT

    @property
    def is_production(self) -> bool:
        return self.app_env == AppEnvironment.PRODUCTION

    @property
    def is_testing(self) -> bool:
        return self.app_env == AppEnvironment.TESTING

    @property
    def budget_thresholds(self) -> list[int]:
        """Parse budget alert thresholds from comma-separated string."""
        return [int(t.strip()) for t in self.budget_alert_thresholds.split(",")]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Get application settings (cached singleton).

    Call this instead of constructing Settings() directly —
    ensures a single instance is reused across the application.
    """
    return Settings()
