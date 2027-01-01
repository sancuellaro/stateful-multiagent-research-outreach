"""Application settings loaded from environment (pydantic-settings)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_TOKENS: frozenset[str] = frozenset(
    {
        "",
        "__GENERATE__",
        "changeme",
        "change-me",
        "replace-me",
        "REPLACE_ME",
        "your-secret-here",
    }
)


def _is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {p.lower() for p in _PLACEHOLDER_TOKENS if p}:
        return True
    return normalized.startswith("__generate")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_host: str = Field(validation_alias="POSTGRES_HOST")
    postgres_port: int = Field(validation_alias="POSTGRES_PORT")
    postgres_db: str = Field(validation_alias="POSTGRES_DB")
    postgres_app_user: str = Field(validation_alias="POSTGRES_APP_USER")
    db_app_password: str = Field(validation_alias="DB_APP_PASSWORD")
    postgres_superuser: str = Field(validation_alias="POSTGRES_SUPERUSER")
    db_admin_password: str = Field(validation_alias="DB_ADMIN_PASSWORD")

    database_url: str = Field(validation_alias="DATABASE_URL")
    database_url_sync: str = Field(validation_alias="DATABASE_URL_SYNC")

    jwt_secret: str = Field(validation_alias="JWT_SECRET")
    master_encryption_key: str = Field(validation_alias="MASTER_ENCRYPTION_KEY")
    service_token_secret: str = Field(validation_alias="SERVICE_TOKEN_SECRET")

    seed_admin_email: str = Field(validation_alias="SEED_ADMIN_EMAIL")
    seed_admin_password: str = Field(validation_alias="SEED_ADMIN_PASSWORD")

    signup_mode: Literal["closed", "invite", "open"] = Field(
        validation_alias="SIGNUP_MODE",
        default="invite",
    )

    @field_validator("signup_mode", mode="before")
    @classmethod
    def normalize_signup_mode(cls, value: object) -> object:
        if value == "invite_only":
            return "invite"
        if value in {"signup", "enabled"}:
            return "open"
        if value == "disabled":
            return "closed"
        return value

    llm_provider: str = Field(validation_alias="LLM_PROVIDER", default="mock")
    embedding_dim: int = Field(validation_alias="EMBEDDING_DIM", default=1536)
    worker_heartbeat_max_age_seconds: int = Field(
        validation_alias="WORKER_HEARTBEAT_MAX_AGE_SECONDS",
        default=90,
    )
    import_max_bytes: int = Field(validation_alias="IMPORT_MAX_BYTES", default=5_000_000)
    import_max_pdf_pages: int = Field(validation_alias="IMPORT_MAX_PDF_PAGES", default=30)
    import_parse_timeout_seconds: int = Field(
        validation_alias="IMPORT_PARSE_TIMEOUT_SECONDS",
        default=60,
    )

    mcp_http_host: str = Field(validation_alias="MCP_HTTP_HOST", default="127.0.0.1")
    mcp_http_port: int = Field(validation_alias="MCP_HTTP_PORT", default=8766)
    mcp_http_url: str = Field(validation_alias="MCP_HTTP_URL", default="")
    tool_transport: Literal["mcp", "inprocess"] = Field(
        validation_alias="TOOL_TRANSPORT",
        default="inprocess",
    )
    mcp_health_port: int = Field(validation_alias="MCP_HEALTH_PORT", default=8765)
    mcp_tool_timeout_seconds: int = Field(
        validation_alias="MCP_TOOL_TIMEOUT_SECONDS",
        default=30,
    )
    mcp_output_max_bytes: int = Field(validation_alias="MCP_OUTPUT_MAX_BYTES", default=32_768)
    mcp_max_calls_per_run: int = Field(validation_alias="MCP_MAX_CALLS_PER_RUN", default=32)
    mcp_rate_limit_per_minute: int = Field(
        validation_alias="MCP_RATE_LIMIT_PER_MINUTE",
        default=120,
    )

    company_research_max_pages: int = Field(
        validation_alias="COMPANY_RESEARCH_MAX_PAGES",
        default=5,
    )
    company_research_cache_ttl_seconds: int = Field(
        validation_alias="COMPANY_RESEARCH_CACHE_TTL_SECONDS",
        default=86_400,
    )
    opportunity_role_fit_top_n: int = Field(
        validation_alias="OPPORTUNITY_ROLE_FIT_TOP_N",
        default=10,
    )

    agent_max_llm_calls: int = Field(validation_alias="AGENT_MAX_LLM_CALLS", default=48)
    agent_max_tool_calls: int = Field(validation_alias="AGENT_MAX_TOOL_CALLS", default=64)
    agent_max_tokens: int = Field(validation_alias="AGENT_MAX_TOKENS", default=250_000)
    agent_max_usd: float = Field(validation_alias="AGENT_MAX_USD", default=8.0)
    agent_max_wall_seconds: int = Field(validation_alias="AGENT_MAX_WALL_SECONDS", default=900)
    run_create_rate_limit: int = Field(validation_alias="RUN_CREATE_RATE_LIMIT", default=30)
    run_create_rate_window_seconds: int = Field(
        validation_alias="RUN_CREATE_RATE_WINDOW_SECONDS",
        default=60,
    )
    cv_render_timeout_seconds: int = Field(
        validation_alias="CV_RENDER_TIMEOUT_SECONDS",
        default=30,
    )

    api_host: str = Field(validation_alias="API_HOST", default="0.0.0.0")
    api_port: int = Field(validation_alias="API_PORT", default=8000)

    jwt_issuer: str = Field(validation_alias="JWT_ISSUER", default="multiagent-os")
    jwt_audience: str = Field(validation_alias="JWT_AUDIENCE", default="multiagent-os")
    access_token_minutes: int = Field(validation_alias="ACCESS_TOKEN_MINUTES", default=15)
    refresh_token_days: int = Field(validation_alias="REFRESH_TOKEN_DAYS", default=30)

    auth_cookie_secure: bool = Field(validation_alias="AUTH_COOKIE_SECURE", default=False)
    app_origin: str = Field(validation_alias="APP_ORIGIN", default="http://localhost:3000")
    app_env: Literal["development", "production"] = Field(
        validation_alias="APP_ENV",
        default="development",
    )
    cors_allowed_origins: str = Field(
        validation_alias="CORS_ALLOWED_ORIGINS",
        default="",
    )

    langfuse_public_key: str | None = Field(
        validation_alias="LANGFUSE_PUBLIC_KEY",
        default=None,
    )
    langfuse_secret_key: str | None = Field(
        validation_alias="LANGFUSE_SECRET_KEY",
        default=None,
    )
    langfuse_host: str | None = Field(
        validation_alias="LANGFUSE_HOST",
        default=None,
    )
    langfuse_capture_content: bool = Field(
        validation_alias="LANGFUSE_CAPTURE_CONTENT",
        default=False,
    )

    @property
    def json_logs(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origins(self) -> list[str]:
        raw = self.cors_allowed_origins.strip()
        if raw:
            return [part.strip() for part in raw.split(",") if part.strip()]
        return [self.app_origin]

    @field_validator(
        "db_app_password",
        "db_admin_password",
        "jwt_secret",
        "master_encryption_key",
        "service_token_secret",
        "seed_admin_password",
    )
    @classmethod
    def reject_placeholder_secrets(cls, value: str, info: ValidationInfo) -> str:
        field_name = info.field_name
        if _is_placeholder(value):
            msg = (
                f"Configuration error: {field_name} is missing or still a placeholder. "
                "Run ./scripts/setup.sh from the repo root to create .env with generated secrets."
            )
            raise ValueError(msg)
        if len(value) < 16:
            msg = (
                f"Configuration error: {field_name} must be at least 16 characters. "
                "Re-run ./scripts/setup.sh to regenerate .env."
            )
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def ensure_database_urls_match_role(self) -> Settings:
        if self.postgres_app_user not in self.database_url:
            msg = (
                "Configuration error: DATABASE_URL should include POSTGRES_APP_USER "
                f"({self.postgres_app_user})."
            )
            raise ValueError(msg)
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
