"""Unit tests for SQLiteCache.has_valid_entry."""

from database.cache import SQLiteCache


def test_has_valid_entry(tmp_path) -> None:
    cache = SQLiteCache(db_path=tmp_path / "cache.db")
    assert cache.has_valid_entry("rest", "missing") is False
    cache.set("rest", "present", {"ok": True}, ttl_seconds=60)
    assert cache.has_valid_entry("rest", "present") is True
