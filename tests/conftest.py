"""Pytest fixtures for RepoPulse tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from database.cache import SQLiteCache


@pytest.fixture(autouse=True)
def _isolate_env_token(monkeypatch):
    """Prevent unit tests from reading a real GITHUB_TOKEN from the local .env file."""
    monkeypatch.setattr("utils.config.AppConfig.get_env_token", staticmethod(lambda: None))


@pytest.fixture()
def temp_cache(tmp_path: Path) -> SQLiteCache:
    """Provide an isolated SQLiteCache in a temporary directory."""
    return SQLiteCache(db_path=tmp_path / "test_cache.db", default_ttl=3600)
