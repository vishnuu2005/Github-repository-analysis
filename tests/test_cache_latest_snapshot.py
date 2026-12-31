"""Unit tests for SQLiteCache.get_latest_snapshot."""

from database.cache import SQLiteCache


def test_get_latest_snapshot(tmp_path) -> None:
    cache = SQLiteCache(db_path=tmp_path / "cache.db")
    assert cache.get_latest_snapshot("alice") is None
    cache.record_analysis("Alice", repo_count=5, total_stars=10, total_forks=2, avg_health_score=80.0)
    snap = cache.get_latest_snapshot("alice")
    assert snap is not None
    assert snap["repo_count"] == 5
    assert snap["total_stars"] == 10
