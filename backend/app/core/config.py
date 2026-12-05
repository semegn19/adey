"""Application configuration loaded from environment variables."""

import base64
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the BRUH-Enat backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "BRUH-Enat API"
    APP_ENV: Literal["development", "test", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5433/bruh_enat"
    TEST_DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5433/bruh_enat_test"

    JWT_SECRET_KEY: str = "dev-only-change-me-use-at-least-32-random-bytes"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    GUEST_TOKEN_EXPIRE_DAYS: int = 7

    FIELD_ENCRYPTION_KEY: str = ""
    CORS_ORIGINS: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    TRUSTED_HOSTS: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "testserver"]
    )

    LOCAL_STORAGE_DIR: Path = Path("./storage/encrypted")
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    S3_ENDPOINT_URL: str | None = "http://localhost:9000"
    S3_BUCKET: str = "bruh-enat-encrypted"
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_USE_SSL: bool = False
    SIGNED_DOWNLOAD_TTL_SECONDS: int = 300

    KMS_PROVIDER: Literal["local_kek", "aws_kms"] = "local_kek"
    KMS_KEY_ID: str = "local-kek-v1"
    KMS_MASTER_KEY: str = ""

    REFRESH_TOKEN_RETENTION_DAYS: int = 7
    LOCATION_SESSION_RETENTION_HOURS: int = 24
    SAFETY_AUDIO_RETENTION_DAYS: int = 30
    WITHDRAWN_CONSENT_PURGE_DAYS: int = 30
    ENABLE_RETENTION_WORKER: bool = False
    RETENTION_SWEEP_INTERVAL_SECONDS: int = 3600

    REDIS_URL: str = "redis://localhost:6379/0"
    RATE_LIMIT_BACKEND: Literal["memory", "redis"] = "memory"
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10
    SAFETY_RATE_LIMIT_PER_MINUTE: int = 10
    REPORTS_RATE_LIMIT_PER_MINUTE: int = 15
    VERIFICATION_RATE_LIMIT_PER_MINUTE: int = 10
    LOGIN_MAX_FAILED_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_SECONDS: int = 900
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 15
    STEP_UP_TOKEN_EXPIRE_MINUTES: int = 5

    MAX_JSON_BODY_BYTES: int = 1_048_576
    MAX_UPLOAD_BYTES: int = 15_728_640

    NEARBY_SOS_DEFAULT_RADIUS_METERS: int = 1000
    NEARBY_SOS_MIN_RADIUS_METERS: int = 200
    NEARBY_SOS_MAX_RADIUS_METERS: int = 3000
    NEARBY_SOS_MAX_RESPONDERS: int = 5
    NEARBY_SOS_COOLDOWN_SECONDS: int = 600
    NEARBY_PRESENCE_MAX_TTL_MINUTES: int = 30

    K_ANONYMITY_THRESHOLD: int = 5

    GEMINI_API_KEY: str = ""
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FALLBACK_MODELS: list[str] = Field(
        default_factory=lambda: ["gemini-3.5-flash", "gemini-flash-lite-latest"]
    )
    GEMINI_TTS_MODEL: str = "gemini-2.5-flash-preview-tts"
    GEMINI_TTS_VOICE: str = "Kore"
    RAG_LLM_CONCURRENCY: int = 8
    RAG_LLM_TIMEOUT_SECONDS: float = 30.0
    RAG_EMBED_MODEL: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    RAG_EMBED_DIM: int = 384
    RAG_RATE_LIMIT_PER_MINUTE: int = 20
    RAG_HISTORY_RETENTION_DAYS: int = 30
    RAG_COMPACT_THRESHOLD_MESSAGES: int = 24
    RAG_COMPACT_KEEP_MESSAGES: int = 12
    RAG_RETRIEVAL_ONLY: bool = False

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_MODE: Literal["polling", "webhook"] = "polling"
    TELEGRAM_WEBHOOK_SECRET: str = ""
    TELEGRAM_WEBHOOK_URL: str = ""

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        """Enforce strong secrets in production and provide a dev fallback key otherwise."""
        if self.APP_ENV == "production":
            if "change-me" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production.")
            if not self.FIELD_ENCRYPTION_KEY:
                raise ValueError("FIELD_ENCRYPTION_KEY must be set in production.")
            if self.STORAGE_BACKEND != "s3":
                raise ValueError("STORAGE_BACKEND must be 's3' in production.")
            if self.KMS_PROVIDER == "local_kek" and not self.KMS_MASTER_KEY:
                raise ValueError("KMS_MASTER_KEY must be set in production for local_kek.")
            if "ENABLE_RETENTION_WORKER" not in self.model_fields_set:
                self.ENABLE_RETENTION_WORKER = True
            if not self.ENABLE_RETENTION_WORKER:
                raise ValueError("ENABLE_RETENTION_WORKER must be enabled in production.")
            if self.RATE_LIMIT_BACKEND != "redis":
                raise ValueError("RATE_LIMIT_BACKEND must be 'redis' in production.")

            db_parsed = urlparse(self.DATABASE_URL)
            db_host = (db_parsed.hostname or "").lower()
            db_query = (db_parsed.query or "").lower()
            if db_host not in ("localhost", "127.0.0.1", "db", "postgres") and (
                "sslmode=require" not in db_query
                and "sslmode=verify" not in db_query
                and "ssl=true" not in db_query
                and "ssl=require" not in db_query
            ):
                raise ValueError(
                    "External DATABASE_URL must enforce TLS (ssl=require / sslmode=require) "
                    "in production."
                )

            if not self.S3_USE_SSL:
                s3_host = (urlparse(self.S3_ENDPOINT_URL or "").hostname or "").lower()
                if s3_host not in ("localhost", "127.0.0.1", "minio"):
                    raise ValueError(
                        "S3_USE_SSL must be True for external object storage in production."
                    )
        else:
            if not self.FIELD_ENCRYPTION_KEY:
                # Deterministic only within process lifetime unless configured in .env
                self.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")
            if not self.KMS_MASTER_KEY:
                self.KMS_MASTER_KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(
                    "ascii"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
