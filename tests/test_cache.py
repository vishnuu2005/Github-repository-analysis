"""Tests for SQLiteCache WAL mode, TTL expiration, and history."""

from __future__ import annotations

import time


def test_sqlite_cache_wal_mode_enabled(temp_cache):
    with temp_cache._connect() as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert str(mode).lower() == "wal"


def test_sqlite_cache_ttl_expiration(temp_cache):
    temp_cache.set("rest", "short", {"ok": True}, ttl_seconds=1)
    assert temp_cache.get("rest", "short") == {"ok": True}
    time.sleep(1.1)
    assert temp_cache.get("rest", "short") is None


def test_sqlite_cache_user_history_delta(temp_cache):
    temp_cache.record_analysis("vishnuu2005", repo_count=10, total_stars=20, total_forks=5, avg_health_score=70.0)
    temp_cache.record_analysis("vishnuu2005", repo_count=14, total_stars=25, total_forks=7, avg_health_score=78.5)
    delta = temp_cache.get_user_history_delta("vishnuu2005")
    assert delta is not None
    assert delta["repo_delta"] == 4
    assert delta["star_delta"] == 5
    assert delta["health_delta"] == 8.5


def test_sqlite_cache_purge_clear_and_history_limit(temp_cache):
    temp_cache.set("rest", "k1", {"v": 1}, ttl_seconds=3600)
    temp_cache.set("rest", "k2", {"v": 2}, ttl_seconds=1)
    time.sleep(1.1)
    removed = temp_cache.purge_expired()
    assert removed >= 1
    stats = temp_cache.get_stats()
    assert stats["active_entries"] == 1

    temp_cache.record_analysis("u1", 1, 2, 3, 80.0)
    temp_cache.record_analysis("u2", 4, 5, 6, 90.0)
    hist = temp_cache.get_recent_history(limit=1)
    assert len(hist) == 1
    assert hist[0]["username"] == "u2"

    cleared = temp_cache.clear_all()
    assert cleared == 1


def test_sqlite_cache_busy_timeout_configured(temp_cache):
    with temp_cache._connect() as conn:
        timeout_ms = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    assert int(timeout_ms) >= 5000


def test_namespace_ttl_defaults():
    from utils.config import get_namespace_ttl

    assert get_namespace_ttl("events") == 300
    assert get_namespace_ttl("graphql") == 7200
    assert get_namespace_ttl("unknown", 1234) == 1234


def test_sqlite_cache_clear_namespace(temp_cache):
    temp_cache.set("events", "e1", {"ok": 1}, ttl_seconds=3600)
    temp_cache.set("rest", "r1", {"ok": 2}, ttl_seconds=3600)
    removed = temp_cache.clear_namespace("events")
    assert removed == 1
    assert temp_cache.get("events", "e1") is None
    assert temp_cache.get("rest", "r1") == {"ok": 2}
