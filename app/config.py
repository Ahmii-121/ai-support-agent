"""Application settings, loaded from environment / .env via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProviderName = Literal["anthropic", "openai", "fake"]
EmbeddingProviderName = Literal["local", "openai", "voyage", "fake"]

# Shipped defaults for secrets. A production boot that still uses either of
# these is refused (see ``Settings.insecure_defaults``).
DEFAULT_ADMIN_TOKEN = "change-me-in-production"
DEFAULT_AUTH_SECRET = "dev-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    log_json: bool = False
    cors_origins: str = "http://localhost:8000"

    # Datastores
    database_url: str = "postgresql+asyncpg://support:support@localhost:5432/support"
    redis_url: str = "redis://localhost:6379/0"

    # LLM
    llm_provider: LLMProviderName = "fake"
    llm_model: str = "claude-opus-5-5"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1024
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    # Price per 1M tokens, used only to turn token counts into a cost metric.
    # Defaults are 0 so cost reporting is opt-in and never silently stale.
    llm_price_input_per_mtok: float = 0.0
    llm_price_output_per_mtok: float = 0.0

    # Embeddings
    embedding_provider: EmbeddingProviderName = "local"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    voyage_api_key: str | None = None

    # Agent
    handoff_confidence_threshold: float = 0.45
    agent_max_steps: int = 6
    rag_top_k: int = 4

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 30
    rate_limit_window_seconds: int = 60

    # Admin
    admin_token: str = DEFAULT_ADMIN_TOKEN

    # Auth (web-chat session tokens)
    auth_enabled: bool = True
    auth_secret: str = DEFAULT_AUTH_SECRET
    session_ttl_seconds: int = 86400  # 24h

    # Observability
    metrics_enabled: bool = True

    # Operational
    seed_on_start: bool = False

    @field_validator("cors_origins")
    @classmethod
    def _strip_origins(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def insecure_defaults(self) -> list[str]:
        """Names of secrets still left at their shipped defaults."""
        offenders: list[str] = []
        if self.admin_token == DEFAULT_ADMIN_TOKEN:
            offenders.append("ADMIN_TOKEN")
        if self.auth_enabled and self.auth_secret == DEFAULT_AUTH_SECRET:
            offenders.append("AUTH_SECRET")
        return offenders


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton. Override in tests via get_settings.cache_clear()."""
    return Settings()
