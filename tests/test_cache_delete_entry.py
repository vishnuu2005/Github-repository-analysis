"""Unit tests for SQLiteCache.delete."""

from database.cache import SQLiteCache


def test_cache_delete_entry(tmp_path) -> None:
    cache = SQLiteCache(db_path=tmp_path / "cache.db")
    cache.set("rest", "item", {"x": 1})
    assert cache.delete("rest", "item") is True
    assert cache.delete("rest", "item") is False
    assert cache.get("rest", "item") is None
