"""Typed, environment-driven configuration (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    log_json: bool = False

    # LLM
    llm_provider: Literal["groq", "fake"] = "groq"
    groq_api_key: SecretStr | None = None
    llm_model: str = "llama-3.1-8b-instant"
    llm_temperature: float = Field(0.7, ge=0.0, le=2.0)
    llm_timeout_s: float = Field(30.0, gt=0)
    llm_max_attempts: int = Field(3, ge=1, le=10)
    llm_retry_wait_s: float = Field(1.0, ge=0)

    # Generation quality gates
    max_questions: int = Field(10, ge=1, le=50)
    dedupe_threshold: float = Field(0.8, ge=0.0, le=1.0)
    grounding_min_overlap: float = Field(0.5, ge=0.0, le=1.0)
    generation_max_rounds: int = Field(3, ge=1, le=6)

    # RAG
    chunk_size: int = Field(800, ge=100)
    chunk_overlap: int = Field(120, ge=0)
    retrieval_top_k: int = Field(5, ge=1, le=20)
    embedding_model: str | None = None  # set to enable dense retrieval (needs `.[dense]`)
    reranker_model: str | None = None  # cross-encoder reranking of fused candidates (`.[dense]`)
    rerank_candidates: int = Field(20, ge=1, le=100)

    # Guardrails
    guardrails_enabled: bool = True

    # Spaced repetition
    scheduler: Literal["fsrs", "sm2"] = "fsrs"
    target_retention: float = Field(0.9, ge=0.7, le=0.97)
    max_upload_mb: int = Field(10, ge=1)

    # Persistence
    database_url: str = "sqlite:///./data/study_buddy.db"
    db_create_schema: bool = True  # set false when Alembic owns the schema (`alembic upgrade head`)

    # API
    api_key: SecretStr | None = None  # when set, X-API-Key is required
    rate_limit_per_minute: int = Field(60, ge=1)
    api_base_url: str = "http://localhost:8000"
    cors_origins: list[str] = Field(default_factory=list)

    # Multi-user auth (JWT). When disabled every request acts as the single user "public".
    auth_enabled: bool = False
    jwt_secret: SecretStr | None = None
    jwt_ttl_minutes: int = Field(60 * 12, ge=1)
    allow_registration: bool = True

    # Shared state for multi-replica deployments (rate limiting). Unset = in-process.
    redis_url: str | None = None

    # Tracing (OpenTelemetry). Needs `.[otel]`; exports OTLP/HTTP to any compatible backend
    # (Jaeger, Tempo, Grafana, Langfuse, Phoenix...).
    otel_endpoint: str | None = None
    otel_service_name: str = "study-buddy"

    @model_validator(mode="after")
    def _check_auth(self) -> Settings:
        if self.auth_enabled:
            secret = self.jwt_secret.get_secret_value() if self.jwt_secret else ""
            if len(secret) < 32:
                raise ValueError("JWT_SECRET (>= 32 chars) is required when AUTH_ENABLED=true")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
