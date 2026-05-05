"""Application configuration via Pydantic-Settings.

All runtime knobs (models, feature flags, storage, LLM mode) are exposed as
typed fields so callers never reach into the environment directly.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMMode = Literal["anthropic", "stub"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM
    anthropic_api_key: str | None = None
    llm_mode: LLMMode = "anthropic"
    llm_model_primary: str = "claude-sonnet-4-6"
    llm_model_cheap: str = "claude-haiku-4-5"
    llm_model_premium: str = "claude-opus-4-7"
    llm_cache_enabled: bool = True
    llm_max_retries: int = 3

    # Storage
    database_url: str = "sqlite+aiosqlite:///./ai_recruiter.db"

    # Multi-tenant
    default_org_id: str = "demo"

    # Feature flags
    feature_flags: list[str] = Field(
        default_factory=lambda: ["pairwise_tournament", "bias_audit", "interview_kit"]
    )

    # Webhooks
    webhook_url: str | None = None

    # IO
    reports_dir: Path = Path("./out")

    @field_validator("feature_flags", mode="before")
    @classmethod
    def _split_flags(cls, v: object) -> object:
        if isinstance(v, str):
            return [s.strip() for s in v.split(",") if s.strip()]
        return v

    def feature_enabled(self, name: str) -> bool:
        return name in self.feature_flags

    def llm_ready(self) -> bool:
        if self.llm_mode == "stub":
            return True
        return bool(self.anthropic_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Used in tests to refresh settings after env changes."""
    get_settings.cache_clear()
