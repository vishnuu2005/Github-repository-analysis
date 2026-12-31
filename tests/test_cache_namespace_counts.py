"""Unit tests for SQLiteCache.count_by_namespace."""

from database.cache import SQLiteCache


def test_count_by_namespace(tmp_path) -> None:
    cache = SQLiteCache(db_path=tmp_path / "cache.db")
    cache.set("rest", "k1", {"a": 1})
    cache.set("rest", "k2", {"a": 2})
    cache.set("graphql", "g1", {"b": 3})
    assert cache.count_by_namespace() == {"graphql": 1, "rest": 2}
