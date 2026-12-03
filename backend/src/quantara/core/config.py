"""Application settings (pydantic-settings).

Secrets are typed as ``SecretStr`` so they never appear in ``repr``/logs, and are only read
server-side (CLAUDE.md rule 8). Settings are loaded from the environment, the repository
root ``.env`` file and an optional ``backend/.env`` (both gitignored).
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class ProcessRole(StrEnum):
    """ADR-029. Only ``all`` is implemented and supported in v1."""

    ALL = "all"
    API = "api"
    WORKER = "worker"


class Settings(BaseSettings):
    # The repository-root `.env` is the documented location; an optional `backend/.env` is also read
    # (later files win), so a key placed next to the backend code is not silently ignored.
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Environment = Field(default=Environment.DEVELOPMENT, alias="QUANTARA_ENV")
    role: ProcessRole = Field(default=ProcessRole.ALL, alias="QUANTARA_ROLE")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", alias="QUANTARA_LOG_LEVEL"
    )

    database_url: SecretStr = Field(
        default=SecretStr("postgresql+psycopg://quantara:quantara_dev@127.0.0.1:5433/quantara"),
        alias="QUANTARA_DATABASE_URL",
    )
    secret_key: SecretStr = Field(default=SecretStr(""), alias="QUANTARA_SECRET_KEY")
    session_ttl_hours: int = Field(default=12, ge=1, le=168, alias="QUANTARA_SESSION_TTL_HOURS")
    cookie_secure: bool = Field(default=False, alias="QUANTARA_COOKIE_SECURE")
    cors_origins: str = Field(default="http://localhost:5173", alias="QUANTARA_CORS_ORIGINS")

    # Singleton guard (ADR-029)
    singleton_lock_key: int = Field(default=487_000_029, alias="QUANTARA_SINGLETON_LOCK_KEY")
    singleton_watchdog_seconds: float = Field(
        default=5.0, gt=0, alias="QUANTARA_SINGLETON_WATCHDOG_SECONDS"
    )
    # Seconds a starting instance waits for the lock before giving up (0 = fail at once). Hosts
    # that start the new container before stopping the old one (Railway) need a wait here.
    singleton_wait_seconds: float = Field(
        default=0.0, ge=0, le=900, alias="QUANTARA_SINGLETON_WAIT_SECONDS"
    )
    scheduler_enabled: bool = Field(default=True, alias="QUANTARA_SCHEDULER_ENABLED")

    # Provider credentials (P1+). Only presence is ever reported, never values.
    alpaca_api_key_id: SecretStr = Field(default=SecretStr(""), alias="ALPACA_API_KEY_ID")
    alpaca_api_secret_key: SecretStr = Field(default=SecretStr(""), alias="ALPACA_API_SECRET_KEY")
    tiingo_api_token: SecretStr = Field(default=SecretStr(""), alias="TIINGO_API_TOKEN")
    fred_api_key: SecretStr = Field(default=SecretStr(""), alias="FRED_API_KEY")
    sec_edgar_user_agent: str = Field(default="", alias="SEC_EDGAR_USER_AGENT")

    copilot_enabled: bool = Field(default=False, alias="COPILOT_ENABLED")
    openrouter_api_key: SecretStr = Field(default=SecretStr(""), alias="OPENROUTER_API_KEY")
    # OpenRouter model slug (ADR-011: configurable, never hard-coded) and optional fallbacks.
    copilot_model: str = Field(default="", alias="COPILOT_MODEL")
    copilot_fallback_models: str = Field(default="", alias="COPILOT_FALLBACK_MODELS")
    # Upper bound on each model reply. OpenRouter reserves this much credit before each call.
    copilot_max_tokens: int = Field(default=900, ge=256, le=4000, alias="COPILOT_MAX_TOKENS")
    # Optional reasoning effort for models that think by default (e.g. Claude 5): their reasoning
    # tokens count against max_tokens. Empty = provider default; sent only if the model supports it.
    copilot_reasoning_effort: Literal["", "minimal", "low", "medium", "high"] = Field(
        default="", alias="COPILOT_REASONING_EFFORT"
    )
    # Versioned system prompt (copilot/prompts.py); older versions stay available for comparison.
    copilot_prompt_version: Literal["advisor-prompt-1.0.0", "advisor-prompt-2.0.0"] = Field(
        default="advisor-prompt-2.0.0", alias="COPILOT_PROMPT_VERSION"
    )
    # Conversation evidence is kept in server memory only, for this long after the last turn.
    copilot_memory_ttl_minutes: int = Field(
        default=120, ge=5, le=1440, alias="COPILOT_MEMORY_TTL_MINUTES"
    )
    # Shared-AI protection for a classroom deployment (server-side only; users cannot change them).
    # Defaults suit about ten people; 0 disables a limit.
    advisor_requests_per_minute: int = Field(default=6, ge=0, alias="ADVISOR_REQUESTS_PER_MINUTE")
    advisor_daily_requests_per_user: int = Field(
        default=80, ge=0, alias="ADVISOR_DAILY_REQUESTS_PER_USER"
    )
    advisor_concurrent_per_user: int = Field(default=1, ge=0, alias="ADVISOR_CONCURRENT_PER_USER")
    advisor_concurrent_total: int = Field(default=6, ge=0, alias="ADVISOR_CONCURRENT_TOTAL")
    # Model spend (OpenRouter's reported cost) per UTC day; beyond it answers use guided mode.
    advisor_daily_budget_usd: float = Field(default=5.0, ge=0, alias="ADVISOR_DAILY_BUDGET_USD")

    # Accounts. A non-empty code is required to register (keeps a classroom deployment private).
    registration_enabled: bool = Field(default=True, alias="QUANTARA_REGISTRATION_ENABLED")
    registration_code: SecretStr = Field(default=SecretStr(""), alias="QUANTARA_REGISTRATION_CODE")
    # A class often shares one public IP (campus NAT), so this is per hour and generous.
    registrations_per_ip_per_hour: int = Field(
        default=30, ge=1, alias="QUANTARA_REGISTRATIONS_PER_IP_PER_HOUR"
    )
    # Public address used in password-reset links, e.g. https://quantara.example.org
    public_url: str = Field(default="http://127.0.0.1:5173", alias="QUANTARA_PUBLIC_URL")
    # Optional e-mail for password resets. Without SMTP, an administrator issues reset links
    # with `quantara reset-link` (never shown to the requester).
    smtp_host: str = Field(default="", alias="QUANTARA_SMTP_HOST")
    smtp_port: int = Field(default=587, alias="QUANTARA_SMTP_PORT")
    smtp_user: str = Field(default="", alias="QUANTARA_SMTP_USER")
    smtp_password: SecretStr = Field(default=SecretStr(""), alias="QUANTARA_SMTP_PASSWORD")
    smtp_from: str = Field(default="", alias="QUANTARA_SMTP_FROM")

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_driver(cls, value: object) -> object:
        """Hosted Postgres (Railway, Heroku-style) hands out ``postgres://`` or ``postgresql://``
        URLs; Quantara ships only the psycopg 3 driver, so name it explicitly."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if isinstance(raw, str):
            for prefix in ("postgres://", "postgresql://"):
                if raw.startswith(prefix):
                    return "postgresql+psycopg://" + raw[len(prefix) :]
        return value

    @field_validator("role")
    @classmethod
    def _only_all_supported(cls, value: ProcessRole) -> ProcessRole:
        if value is not ProcessRole.ALL:
            msg = (
                f"QUANTARA_ROLE={value.value} is not supported in v1; only 'all' is implemented "
                "(ADR-029 documents the future api/worker split)."
            )
            raise ValueError(msg)
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.env is Environment.PRODUCTION

    def require_runtime_secrets(self) -> None:
        """Fail fast in production if mandatory secrets are missing."""
        if self.is_production and len(self.secret_key.get_secret_value()) < 32:
            msg = "QUANTARA_SECRET_KEY must be set (>= 32 chars) in production."
            raise RuntimeError(msg)

    def secret_values(self) -> list[str]:
        """All non-empty secret values, used by the log redaction processor."""
        values: list[str] = []
        for name in type(self).model_fields:
            attr = getattr(self, name)
            if isinstance(attr, SecretStr):
                raw = attr.get_secret_value()
                if raw:
                    values.append(raw)
                    if name == "database_url" and "@" in raw and ":" in raw.split("@")[0]:
                        # also redact the bare password component of the DSN
                        password = raw.split("@")[0].rsplit(":", 1)[-1]
                        if len(password) >= 4:
                            values.append(password)
        return values


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
