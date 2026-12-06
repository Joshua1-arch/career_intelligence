"""Application settings and YAML source registry loader."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_DEFAULT_SOURCES_PATH = _BACKEND_DIR / "config" / "sources.yaml"


class Settings(BaseSettings):
    """Runtime settings loaded from environment / .env file."""

    app_name: str = "Career Intelligence"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = f"sqlite:///{(_BACKEND_DIR.parent / 'career_intelligence.db').as_posix()}"
    sources_config_path: Path = Field(default=_DEFAULT_SOURCES_PATH)
    http_timeout_seconds: float = 15.0
    http_max_retries: int = 3
    http_max_redirects: int = 5

    # Single unified AI provider configuration (Phase 3)
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str | None = None
    openai_timeout_seconds: float = 30.0
    openai_max_retries: int = 3
    interview_brief_daily_limit: int = 100

    # Optional external discovery source credentials (Phase 5 — never required)
    reddit_client_id: str | None = None
    reddit_client_secret: str | None = None
    reddit_user_agent: str = "CareerIntelligence/0.4 (job-discovery)"
    x_bearer_token: str | None = None
    linkedin_access_token: str | None = None
    meta_access_token: str | None = None

    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_DIR.parent / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


def load_sources_config(path: Path | None = None) -> dict[str, Any]:
    """Load the YAML source registry safely; returns empty dict if missing."""
    cfg_path = path or get_settings().sources_config_path
    if not cfg_path.exists():
        return {}
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    sources = raw.get("sources", {})
    return sources if isinstance(sources, dict) else {}
