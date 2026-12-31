"""SQLite caching and analysis history storage for RepoPulse."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from utils.config import get_config
from utils.logger import get_logger

logger = get_logger(__name__)


class SQLiteCache:
    """Thread-safe SQLite cache for GitHub API responses and analysis history."""

    def __init__(self, db_path: Path | str | None = None, default_ttl: int | None = None) -> None:
        config = get_config()
        self.db_path = Path(db_path) if db_path else config.db_path
        self.default_ttl = config.cache_ttl_seconds if default_ttl is None else default_ttl
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA cache_size=-4000")
        return conn

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS api_cache (
                    cache_key TEXT PRIMARY KEY,
                    namespace TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_api_cache_expires
                ON api_cache (expires_at)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    analyzed_at REAL NOT NULL,
                    repo_count INTEGER NOT NULL,
                    total_stars INTEGER NOT NULL,
                    total_forks INTEGER NOT NULL,
                    avg_health_score REAL,
                    metadata TEXT
                )
                """
            )
            conn.commit()
        self.purge_stale_errors()

    def purge_stale_errors(self) -> int:
        """Remove expired entries and any cached error payloads from previous runs."""
        now = time.time()
        removed = 0
        try:
            with self._connect() as conn:
                cur1 = conn.execute("DELETE FROM api_cache WHERE expires_at < ?", (now,))
                removed += cur1.rowcount
                rows = conn.execute("SELECT cache_key, payload FROM api_cache").fetchall()
                bad_keys: list[str] = []
                for row in rows:
                    try:
                        data = json.loads(row["payload"])
                    except json.JSONDecodeError:
                        bad_keys.append(row["cache_key"])
                        continue
                    if isinstance(data, dict):
                        status = data.get("status")
                        if status in (401, 403, 429, 500, 502, 503, 504):
                            bad_keys.append(row["cache_key"])
                        elif data.get("error") or (data.get("available") is False and data.get("error")):
                            bad_keys.append(row["cache_key"])
                if bad_keys:
                    conn.executemany(
                        "DELETE FROM api_cache WHERE cache_key = ?",
                        [(k,) for k in bad_keys],
                    )
                    removed += len(bad_keys)
                conn.commit()
        except sqlite3.Error as exc:
            logger.warning("Failed to purge stale cache errors: %s", exc)
        return removed

    @staticmethod
    def make_key(namespace: str, identifier: str) -> str:
        """Create a deterministic hashed cache key."""
        digest = hashlib.sha256(f"{namespace}:{identifier}".encode("utf-8")).hexdigest()
        return f"{namespace}:{digest}"

    def get(self, namespace: str, identifier: str) -> Any | None:
        """Return cached JSON-deserialized value if present and unexpired."""
        key = self.make_key(namespace, identifier)
        now = time.time()
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT payload, expires_at FROM api_cache WHERE cache_key = ?",
                    (key,),
                ).fetchone()
                if row is None:
                    return None
                if row["expires_at"] < now:
                    conn.execute("DELETE FROM api_cache WHERE cache_key = ?", (key,))
                    conn.commit()
                    return None
                return json.loads(row["payload"])
        except (sqlite3.Error, json.JSONDecodeError) as exc:
            logger.warning("Cache read failed for %s: %s", namespace, exc)
            return None

    def set(
        self,
        namespace: str,
        identifier: str,
        value: Any,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store a JSON-serializable value in the SQLite cache."""
        ttl = self.default_ttl if ttl_seconds is None else ttl_seconds
        if ttl <= 0:
            return
        key = self.make_key(namespace, identifier)
        now = time.time()
        expires_at = now + ttl
        try:
            payload = json.dumps(value)
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO api_cache (cache_key, namespace, payload, created_at, expires_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        payload = excluded.payload,
                        created_at = excluded.created_at,
                        expires_at = excluded.expires_at
                    """,
                    (key, namespace, payload, now, expires_at),
                )
                conn.commit()
        except (sqlite3.Error, TypeError) as exc:
            logger.warning("Cache write failed for %s: %s", namespace, exc)

    def purge_expired(self) -> int:
        """Delete expired cache entries and return count removed."""
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM api_cache WHERE expires_at < ?", (now,))
            conn.commit()
            return cur.rowcount

    def clear_namespace(self, namespace: str) -> int:
        """Clear cached entries belonging to a specific namespace."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM api_cache WHERE namespace = ?", (namespace,))
            conn.commit()
            return cur.rowcount

    def clear_all(self) -> int:
        """Clear all cached API responses."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM api_cache")
            conn.commit()
            return cur.rowcount

    def get_stats(self) -> dict[str, Any]:
        """Return cache entry counts and database size in KB."""
        now = time.time()
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) AS cnt FROM api_cache").fetchone()["cnt"]
            active = conn.execute(
                "SELECT COUNT(*) AS cnt FROM api_cache WHERE expires_at >= ?", (now,)
            ).fetchone()["cnt"]
            history_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM analysis_history"
            ).fetchone()["cnt"]
        size_kb = round(self.db_path.stat().st_size / 1024, 2) if self.db_path.exists() else 0.0
        return {
            "total_entries": total,
            "active_entries": active,
            "history_entries": history_count,
            "db_size_kb": size_kb,
        }

    def record_analysis(
        self,
        username: str,
        repo_count: int,
        total_stars: int,
        total_forks: int,
        avg_health_score: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Record a completed profile analysis in history."""
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO analysis_history
                    (username, analyzed_at, repo_count, total_stars, total_forks, avg_health_score, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        username.lower(),
                        time.time(),
                        repo_count,
                        total_stars,
                        total_forks,
                        avg_health_score,
                        json.dumps(metadata or {}),
                    ),
                )
                conn.commit()
        except sqlite3.Error as exc:
            logger.warning("Failed to record analysis history: %s", exc)

    def get_recent_history(self, limit: int = 15) -> list[dict[str, Any]]:
        """Return the most recent profile analyses."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT username, analyzed_at, repo_count, total_stars, total_forks, avg_health_score, metadata
                FROM analysis_history
                ORDER BY analyzed_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["metadata"] = json.loads(item["metadata"]) if item["metadata"] else {}
            except json.JSONDecodeError:
                item["metadata"] = {}
            results.append(item)
        return results

    def get_user_history_delta(self, username: str) -> dict[str, Any] | None:
        """Compare the latest two recorded snapshots for a username."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT repo_count, total_stars, total_forks, avg_health_score, analyzed_at
                FROM analysis_history
                WHERE username = ?
                ORDER BY analyzed_at DESC
                LIMIT 2
                """,
                (username.lower(),),
            ).fetchall()
        if len(rows) < 2:
            return None
        latest, prev = dict(rows[0]), dict(rows[1])
        health_delta = (
            round(latest["avg_health_score"] - prev["avg_health_score"], 1)
            if latest["avg_health_score"] is not None and prev["avg_health_score"] is not None
            else None
        )
        return {
            "repo_delta": latest["repo_count"] - prev["repo_count"],
            "star_delta": latest["total_stars"] - prev["total_stars"],
            "fork_delta": latest["total_forks"] - prev["total_forks"],
            "health_delta": health_delta,
        }


    def count_by_namespace(self) -> dict[str, int]:
        """Return active cache entry counts grouped by namespace."""
        now = time.time()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT namespace, COUNT(*) AS cnt
                FROM api_cache
                WHERE expires_at >= ?
                GROUP BY namespace
                """,
                (now,),
            ).fetchall()
        return {str(row["namespace"]): int(row["cnt"]) for row in rows}


    def has_valid_entry(self, namespace: str, identifier: str) -> bool:
        """Return True if an unexpired cache entry exists for namespace/identifier."""
        key = self.make_key(namespace, identifier)
        now = time.time()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM api_cache WHERE cache_key = ? AND expires_at >= ?",
                (key, now),
            ).fetchone()
        return row is not None


    def delete(self, namespace: str, identifier: str) -> bool:
        """Delete a single cache entry and return True if a row was removed."""
        key = self.make_key(namespace, identifier)
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM api_cache WHERE cache_key = ?", (key,))
            conn.commit()
            return cur.rowcount > 0


    def get_latest_snapshot(self, username: str) -> dict[str, Any] | None:
        """Return the most recent recorded analysis snapshot for a username."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT username, analyzed_at, repo_count, total_stars, total_forks, avg_health_score
                FROM analysis_history
                WHERE username = ?
                ORDER BY analyzed_at DESC
                LIMIT 1
                """,
                (username.lower(),),
            ).fetchone()
        return dict(row) if row is not None else None
