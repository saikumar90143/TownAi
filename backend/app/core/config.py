from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven application configuration. No secrets or credentials in defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "TownPulse API"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    database_url: str | None = None
    database_pool_size: int = 5
    database_max_overflow: int = 10

    redis_url: str | None = None

    # Auth & Session settings (set AUTH_SECRET_KEY in environment for staging/production)
    auth_secret_key: str = ""
    session_ttl_seconds: int = 60 * 60 * 24 * 7  # 7 days
    session_cookie_name: str = "tp_session"
    csrf_cookie_name: str = "tp_csrf"
    cookie_secure: bool | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # OTP & Rate Limit settings
    otp_ttl_seconds: int = 120
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 30
    otp_rate_limit_max: int = 5
    otp_rate_limit_window_seconds: int = 900
    login_rate_limit_max: int = 5
    login_rate_limit_window_seconds: int = 900
    search_rate_limit_max: int = 60
    search_rate_limit_window_seconds: int = 60
    ai_search_rate_limit_max: int = 20
    ai_search_rate_limit_window_seconds: int = 60

    # Media uploads & object storage abstraction (local for dev; s3/r2/gcs for production)
    media_storage_provider: Literal["local", "s3", "r2", "gcs"] = "local"
    media_storage_dir: str = "uploads"
    media_max_size_bytes: int = 5 * 1024 * 1024  # 5 MB
    media_min_width_px: int = 64
    media_min_height_px: int = 64
    media_max_width_px: int = 4096
    media_max_height_px: int = 4096
    media_s3_bucket: str | None = None
    media_s3_region: str = "auto"
    media_s3_endpoint_url: str | None = None
    media_s3_access_key_id: str | None = None
    media_s3_secret_access_key: str | None = None
    media_public_base_url: str | None = None

    # Map provider abstraction (server-side proxy; keys never exposed to frontend)
    map_provider: Literal["nominatim", "google", "mappls"] = "nominatim"
    map_api_key: str | None = None
    map_timeout_seconds: float = 4.0
    map_default_town_radius_km: float = 25.0

    # Discoverability / tag limits
    business_max_tags: int = 10

    # AI Search & Menu Vision settings (leave AI_API_KEY empty to use local fallback)
    ai_provider: Literal["heuristic", "gemini", "openai_compat"] = "heuristic"
    ai_base_url: str | None = None
    ai_api_key: str | None = None
    ai_model: str = "gemini-3.8-flash"
    ai_timeout_seconds: float = 3.0
    ai_max_retries: int = 1

    # Payment provider settings (mock by default; never expose secrets to frontend)
    payment_provider: Literal["mock", "razorpay"] = "mock"
    payment_key_id: str | None = None
    payment_key_secret: str | None = None
    payment_webhook_secret: str = ""

    @property
    def effective_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env not in ("local", "test")

    def validate_production_readiness(self) -> None:
        """Fail fast in staging/production when critical security config is unsafe."""
        if self.app_env not in ("staging", "production"):
            return
        errors: list[str] = []
        if self.debug:
            errors.append("DEBUG must be false in staging/production.")
        if not self.database_url:
            errors.append("DATABASE_URL must be configured in staging/production.")
        if len(self.auth_secret_key.strip()) < 32:
            errors.append("AUTH_SECRET_KEY must be at least 32 characters in staging/production.")
        if not self.effective_cookie_secure:
            errors.append("COOKIE_SECURE must be true in staging/production.")
        if any(origin.strip() == "*" for origin in self.cors_origins):
            errors.append("CORS_ORIGINS must not contain wildcard '*' in staging/production.")
        if self.payment_provider != "mock" and len(self.payment_webhook_secret.strip()) < 16:
            errors.append(
                "PAYMENT_WEBHOOK_SECRET must be set (>= 16 chars) for non-mock payment providers."
            )
        if errors:
            raise ValueError("Unsafe production configuration: " + "; ".join(errors))

    @field_validator("database_url", "redis_url", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip():
            return None
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
