from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.market_config import MarketSessionMode

# Project-root .env so DATABASE_URL is loaded regardless of uvicorn/worker cwd (Windows-friendly).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")



class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        ...,
        description="SQLAlchemy URL, e.g. postgresql+psycopg2://user:pass@host/db",
    )
    telegram_bot_token: str = Field(default="", description="Telegram Bot API token")
    telegram_chat_id: str = Field(default="", description="Chat ID to receive alerts")
    monitor_interval_seconds: int = Field(default=60, ge=1)
    log_level: str = Field(default="INFO")
    market_session_mode: MarketSessionMode = Field(
        default=MarketSessionMode.always_on,
        description="When the worker may fetch prices (US/Eastern windows unless always_on).",
    )
    worker_stale_seconds: int | None = Field(
        default=None,
        ge=1,
        description="Heartbeat older than this (seconds) => stale; default 2 * MONITOR_INTERVAL_SECONDS.",
    )
    telegram_http_timeout_seconds: float = Field(
        default=20.0,
        ge=1.0,
        description="Telegram HTTP read/write timeout (seconds).",
    )
    telegram_max_retries: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Total send attempts (including the first) before giving up.",
    )
    telegram_retry_backoff_seconds: float = Field(
        default=1.0,
        ge=0.0,
        description="Linear backoff multiplier between retries (sleep = backoff * attempt_index).",
    )
    price_http_timeout_seconds: float = Field(
        default=15.0,
        ge=1.0,
        description="HTTP timeout for price provider requests.",
    )
    max_quote_age_seconds: int = Field(
        default=0,
        ge=0,
        description="Reject quotes older than this for alerting (0 = disabled). Unknown quote_time is treated as stale when enabled.",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        if isinstance(v, str) and v.startswith("postgres://"):
            return v.replace("postgres://", "postgresql://", 1)
        return v

    @field_validator("database_url", mode="after")
    @classmethod
    def database_url_nonempty(cls, v: str) -> str:
        s = str(v).strip()
        if not s:
            raise ValueError(
                "DATABASE_URL is empty. Set it in .env at the project root or in the environment.",
            )
        return s

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        if url.startswith("postgresql://") and "+psycopg2" not in url.split("://", 1)[0]:
            return url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
