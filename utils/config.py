"""Configuration management for RepoPulse."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)


@dataclass(frozen=True)
class AppConfig:
    """Application configuration loaded from environment variables."""

    app_name: str = "RepoPulse"
    github_api_base: str = "https://api.github.com"
    github_graphql_url: str = "https://api.github.com/graphql"
    db_path: Path = BASE_DIR / "repopulse_cache.db"
    cache_ttl_seconds: int = int(os.getenv("REPOPULSE_CACHE_TTL_SECONDS", "3600"))
    request_timeout: int = int(os.getenv("REPOPULSE_REQUEST_TIMEOUT", "15"))
    max_workers: int = int(os.getenv("REPOPULSE_MAX_WORKERS", "3"))
    max_retries: int = 3
    log_level: str = os.getenv("REPOPULSE_LOG_LEVEL", "INFO")

    @staticmethod
    def get_env_token() -> str | None:
        """Reload .env and return the GitHub token if configured."""
        if ENV_PATH.exists():
            load_dotenv(dotenv_path=ENV_PATH, override=True)
        token = os.getenv("GITHUB_TOKEN", "").strip()
        return token if token else None


def get_config() -> AppConfig:
    """Return an immutable AppConfig instance."""
    return AppConfig()
