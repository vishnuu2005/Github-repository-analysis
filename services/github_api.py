"""GitHub REST and GraphQL API client with auth verification, rate limits, retries, and caching."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests
from requests.adapters import HTTPAdapter

from database.cache import SQLiteCache
from utils.config import get_config, get_namespace_ttl
from utils.logger import get_logger, redact_secrets
from utils.validators import validate_github_username, validate_repo_name

logger = get_logger(__name__)


class GitHubAPIError(Exception):
    """Base exception for GitHub API errors."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(redact_secrets(message))
        self.status_code = status_code


class AuthenticationError(GitHubAPIError):
    """Raised when GitHub rejects the provided token (HTTP 401)."""

    def __init__(self, message: str = "GitHub authentication failed (HTTP 401). Check your GITHUB_TOKEN.") -> None:
        super().__init__(message, status_code=401)


class UserNotFoundError(GitHubAPIError):
    """Raised when a GitHub user or organization does not exist."""


class RateLimitError(GitHubAPIError):
    """Raised when a primary or secondary GitHub API rate limit is exceeded."""

    def __init__(
        self,
        message: str,
        reset_timestamp: int | None = None,
        status_code: int = 403,
        resource: str = "core",
        is_secondary: bool = False,
    ) -> None:
        super().__init__(message, status_code=status_code)
        self.reset_timestamp = reset_timestamp
        self.resource = resource
        self.is_secondary = is_secondary


@dataclass
class RateLimitBucket:
    """Rate limit state for a single GitHub API resource (core, search, graphql)."""

    limit: int | None = None
    remaining: int | None = None
    reset_at: int | None = None

    @property
    def reset_iso(self) -> str | None:
        if not self.reset_at:
            return None
        return datetime.fromtimestamp(self.reset_at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    @property
    def seconds_until_reset(self) -> int | None:
        if not self.reset_at:
            return None
        return max(int(self.reset_at - time.time()), 0)

    @property
    def remaining_pct(self) -> float | None:
        if self.limit is None or self.remaining is None or self.limit <= 0:
            return None
        return round((self.remaining / self.limit) * 100.0, 1)

    def to_dict(self) -> dict[str, Any]:
        return {
            "limit": self.limit,
            "remaining": self.remaining,
            "reset_at": self.reset_at,
            "reset_iso": self.reset_iso,
            "seconds_until_reset": self.seconds_until_reset,
            "remaining_pct": self.remaining_pct,
        }


@dataclass
class RateLimitInfo:
    """Tracks core, search, and GraphQL rate limits independently."""

    core: RateLimitBucket = field(default_factory=RateLimitBucket)
    search: RateLimitBucket = field(default_factory=RateLimitBucket)
    graphql: RateLimitBucket = field(default_factory=RateLimitBucket)
    authenticated: bool = False
    authenticated_login: str | None = None
    source: str = "headers"

    @property
    def limit(self) -> int | None:
        return self.core.limit

    @property
    def remaining(self) -> int | None:
        return self.core.remaining

    @property
    def reset_at(self) -> int | None:
        return self.core.reset_at

    @property
    def reset_iso(self) -> str | None:
        return self.core.reset_iso

    def to_dict(self) -> dict[str, Any]:
        return {
            "limit": self.core.limit,
            "remaining": self.core.remaining,
            "reset_at": self.core.reset_at,
            "reset_iso": self.core.reset_iso,
            "core": self.core.to_dict(),
            "search": self.search.to_dict(),
            "graphql": self.graphql.to_dict(),
            "authenticated": self.authenticated,
            "authenticated_login": self.authenticated_login,
            "source": self.source,
        }


@dataclass
class PaginatedResult:
    """Container for paginated GitHub API results with completeness metadata."""

    items: list[dict[str, Any]] = field(default_factory=list)
    available: bool = True
    truncated: bool = False
    empty: bool = False
    error: str | None = None
    pages_fetched: int = 0


class GitHubClient:
    """Thread-safe GitHub REST & GraphQL client."""

    def __init__(
        self,
        token: str | None = None,
        cache: SQLiteCache | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.config = get_config()
        resolved_token = token.strip() if token and token.strip() else self.config.get_env_token()
        self._token = resolved_token
        self.cache = cache or SQLiteCache()
        self.session = session or self._build_session()
        self.rate_limit = RateLimitInfo(authenticated=bool(self._token))
        self._concurrency_sem = threading.Semaphore(self.config.max_workers)
        self._verified_user: dict[str, Any] | None = None
        self.api_requests_made: int = 0
        self.cache_hits: int = 0
        self._stats_lock = threading.Lock()
        self._owns_session = session is None

    def close(self) -> None:
        """Close owned HTTP session resources."""
        if self._owns_session and hasattr(self.session, "close"):
            self.session.close()

    def __enter__(self) -> GitHubClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    @staticmethod
    def _parse_retry_after(retry_after: str | None, attempt: int) -> float:
        if retry_after:
            if retry_after.strip().isdigit():
                return float(min(max(int(retry_after.strip()), 1), 15))
            try:
                target = parsedate_to_datetime(retry_after)
                if target.tzinfo is None:
                    target = target.replace(tzinfo=timezone.utc)
                delta = (target - datetime.now(timezone.utc)).total_seconds()
                return float(min(max(delta, 1.0), 15.0))
            except (TypeError, ValueError):
                pass
        return float(min(2.0 * (2**attempt), 15.0))

    @staticmethod
    def _build_session() -> requests.Session:
        sess = requests.Session()
        adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10)
        sess.mount("https://", adapter)
        sess.mount("http://", adapter)
        return sess

    @property
    def is_authenticated(self) -> bool:
        return bool(self._token)

    @staticmethod
    def _validate_owner(owner: str) -> str:
        ok, res = validate_github_username(owner)
        if not ok:
            raise ValueError(f"Invalid GitHub owner '{owner}': {res}")
        return res

    @staticmethod
    def _validate_owner_repo(owner: str, repo: str) -> tuple[str, str]:
        clean_owner = GitHubClient._validate_owner(owner)
        ok, res = validate_repo_name(repo)
        if not ok:
            raise ValueError(f"Invalid GitHub repository '{repo}': {res}")
        return clean_owner, res

    def get_with_etag(self, endpoint: str, cache_namespace: str = "etag") -> tuple[Any, int, bool]:
        """Perform a conditional GET with If-None-Match so 304 responses cost zero quota."""
        url = endpoint if endpoint.startswith("http") else f"{self.config.github_api_base}{endpoint}"
        cache_id = f"{url}|auth={self.is_authenticated}"
        cached = self.cache.get(cache_namespace, cache_id)
        extra_headers: dict[str, str] = {}
        if isinstance(cached, dict) and cached.get("etag"):
            extra_headers["If-None-Match"] = cached["etag"]

        headers = {**self._headers(), **extra_headers}
        with self._stats_lock:
            self.api_requests_made += 1
        resp = self.session.request("GET", url, headers=headers, timeout=self.config.request_timeout)
        self._update_rate_limit(resp)
        if resp.status_code == 304 and isinstance(cached, dict):
            with self._stats_lock:
                self.cache_hits += 1
            return cached.get("data"), 200, True
        if resp.ok:
            data = resp.json()
            etag = resp.headers.get("ETag")
            if etag:
                self.cache.set(cache_namespace, cache_id, {"etag": etag, "data": data})
            return data, resp.status_code, False
        return None, resp.status_code, False

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "RepoPulse-Analytics/1.0",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _update_rate_limit(self, response: requests.Response) -> None:
        limit = response.headers.get("X-RateLimit-Limit")
        remaining = response.headers.get("X-RateLimit-Remaining")
        reset = response.headers.get("X-RateLimit-Reset")
        resource = (response.headers.get("X-RateLimit-Resource") or "core").lower()
        if limit is not None and remaining is not None:
            try:
                bucket = RateLimitBucket(
                    limit=int(limit),
                    remaining=int(remaining),
                    reset_at=int(reset) if reset else None,
                )
                if resource == "search":
                    self.rate_limit.search = bucket
                elif resource == "graphql":
                    self.rate_limit.graphql = bucket
                else:
                    self.rate_limit.core = bucket
                self.rate_limit.authenticated = bool(self._token)
                self.rate_limit.source = "headers"
            except ValueError:
                pass

    def _request(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> requests.Response:
        """Execute an HTTP request with auth headers, 401/403/429 handling, and backoff."""
        last_exc: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            try:
                with self._stats_lock:
                    self.api_requests_made += 1
                with self._concurrency_sem:
                    resp = self.session.request(
                        method=method,
                        url=url,
                        headers=self._headers(),
                        params=params,
                        json=json_body,
                        timeout=self.config.request_timeout,
                    )
                self._update_rate_limit(resp)

                if resp.status_code == 401:
                    raise AuthenticationError(
                        "GitHub token is invalid, expired, or revoked (HTTP 401). "
                        "Update GITHUB_TOKEN in your .env file."
                    )

                if resp.status_code in (403, 429):
                    remaining = resp.headers.get("X-RateLimit-Remaining")
                    resource = (resp.headers.get("X-RateLimit-Resource") or "core").lower()
                    retry_after = resp.headers.get("Retry-After")
                    body_text = (resp.text or "").lower()
                    reset_ts = resp.headers.get("X-RateLimit-Reset")
                    reset_int = int(reset_ts) if reset_ts and reset_ts.isdigit() else None

                    is_secondary = (
                        resp.status_code == 429
                        or retry_after is not None
                        or "secondary rate limit" in body_text
                        or "abuse" in body_text
                    )
                    is_primary_rl = remaining == "0" or "rate limit exceeded" in body_text

                    if is_secondary:
                        wait_s = self._parse_retry_after(retry_after, attempt)
                        if attempt < self.config.max_retries:
                            logger.warning(
                                "Secondary rate limit (%s) on %s; waiting %.1fs (attempt %d/%d)",
                                resp.status_code,
                                url,
                                wait_s,
                                attempt + 1,
                                self.config.max_retries,
                            )
                            time.sleep(wait_s)
                            continue
                        raise RateLimitError(
                            f"GitHub secondary rate limit ({resp.status_code}) on {resource}. "
                            "Please wait a moment and retry.",
                            reset_timestamp=reset_int,
                            status_code=resp.status_code,
                            resource=resource,
                            is_secondary=True,
                        )

                    if is_primary_rl:
                        reset_note = (
                            f" Resets at {datetime.fromtimestamp(reset_int, tz=timezone.utc).strftime('%H:%M:%S UTC')}."
                            if reset_int
                            else ""
                        )
                        auth_hint = (
                            ""
                            if self.is_authenticated
                            else " Configure GITHUB_TOKEN in .env for 5,000 req/hr."
                        )
                        raise RateLimitError(
                            f"GitHub {resource} rate limit exceeded (HTTP {resp.status_code}).{reset_note}{auth_hint}",
                            reset_timestamp=reset_int,
                            status_code=resp.status_code,
                            resource=resource,
                            is_secondary=False,
                        )

                    # Genuine 403 permission error (not a rate limit)
                    return resp

                if resp.status_code in (500, 502, 503, 504) and attempt < self.config.max_retries:
                    backoff = 1.5 * (2**attempt)
                    logger.warning("GitHub API %s on %s, retrying in %.1fs", resp.status_code, url, backoff)
                    time.sleep(backoff)
                    continue

                return resp
            except (AuthenticationError, RateLimitError):
                raise
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < self.config.max_retries:
                    backoff = 1.5 * (2**attempt)
                    logger.warning("Network error (%s), retrying in %.1fs", exc, backoff)
                    time.sleep(backoff)
                    continue
                raise GitHubAPIError(f"Network error contacting GitHub API: {exc}") from exc

        raise GitHubAPIError(f"Request failed after retries: {last_exc}")

    def _get_json(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
        use_cache: bool = True,
        cache_namespace: str = "rest",
    ) -> tuple[Any, int]:
        """GET a single JSON endpoint with optional SQLite caching (never caches errors)."""
        url = endpoint if endpoint.startswith("http") else f"{self.config.github_api_base}{endpoint}"
        cache_id = f"{url}|{sorted((params or {}).items())}|auth={self.is_authenticated}"
        if use_cache:
            cached = self.cache.get(cache_namespace, cache_id)
            if cached is not None and cached.get("status") in (200, 204, 404, 409):
                with self._stats_lock:
                    self.cache_hits += 1
                return cached["data"], cached["status"]

        resp = self._request("GET", url, params=params)
        if resp.status_code == 404:
            return None, 404
        if resp.status_code == 409:
            data_409 = {"message": "Git Repository is empty."}
            if use_cache:
                self.cache.set(cache_namespace, cache_id, {"data": data_409, "status": 409})
            return data_409, 409
        if resp.status_code == 202:
            return {"message": "GitHub is computing statistics; retry shortly."}, 202
        if resp.status_code == 204:
            return None, 204
        if not resp.ok:
            msg = (resp.text or "")[:300]
            try:
                msg = resp.json().get("message", msg)
            except ValueError:
                pass
            raise GitHubAPIError(f"GitHub API error ({resp.status_code}): {msg}", resp.status_code)

        data = resp.json()
        if use_cache:
            self.cache.set(cache_namespace, cache_id, {"data": data, "status": resp.status_code}, ttl_seconds=get_namespace_ttl(cache_namespace, self.config.cache_ttl_seconds))
        return data, resp.status_code

    def _get_paginated(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
        max_pages: int = 10,
        use_cache: bool = True,
        cache_namespace: str = "paginated",
    ) -> PaginatedResult:
        """Fetch pages up to max_pages using GitHub Link headers and Bearer auth."""
        base_params = dict(params or {})
        base_params.setdefault("per_page", 100)
        url = endpoint if endpoint.startswith("http") else f"{self.config.github_api_base}{endpoint}"
        cache_id = f"{url}|{sorted(base_params.items())}|max={max_pages}|auth={self.is_authenticated}"

        if use_cache:
            cached = self.cache.get(cache_namespace, cache_id)
            if cached is not None and cached.get("available", False) and not cached.get("error"):
                with self._stats_lock:
                    self.cache_hits += 1
                return PaginatedResult(**cached)

        items: list[dict[str, Any]] = []
        next_url: str | None = url
        next_params: dict[str, Any] | None = base_params
        pages_fetched = 0
        truncated = False

        while next_url and pages_fetched < max_pages:
            resp = self._request("GET", next_url, params=next_params)
            if resp.status_code == 202:
                return PaginatedResult(
                    items=[],
                    available=False,
                    error="GitHub is computing statistics (HTTP 202 Accepted); retry shortly.",
                    pages_fetched=pages_fetched,
                )
            if resp.status_code == 409:
                result = PaginatedResult(items=[], available=True, empty=True, pages_fetched=pages_fetched)
                if use_cache:
                    self.cache.set(cache_namespace, cache_id, result.__dict__)
                return result
            if resp.status_code in (404, 403):
                return PaginatedResult(
                    items=[],
                    available=False,
                    error=f"Endpoint unavailable (HTTP {resp.status_code})",
                    pages_fetched=pages_fetched,
                )
            if not resp.ok:
                return PaginatedResult(
                    items=items,
                    available=bool(items),
                    truncated=True,
                    error=f"HTTP {resp.status_code}",
                    pages_fetched=pages_fetched,
                )

            page_data = resp.json()
            if not isinstance(page_data, list):
                return PaginatedResult(
                    items=items,
                    available=bool(items),
                    truncated=bool(items),
                    error=None if items else "Unexpected non-list API response",
                    pages_fetched=pages_fetched,
                )
            items.extend(page_data)
            pages_fetched += 1

            link_next = resp.links.get("next", {}).get("url")
            if link_next:
                if pages_fetched >= max_pages:
                    truncated = True
                    break
                next_url = link_next
                next_params = None
            else:
                next_url = None

        result = PaginatedResult(
            items=items,
            available=True,
            truncated=truncated,
            empty=len(items) == 0,
            pages_fetched=pages_fetched,
        )
        if use_cache:
            self.cache.set(cache_namespace, cache_id, result.__dict__)
        return result

    def verify_authentication(self, use_cache: bool = False) -> dict[str, Any]:
        """Verify token authentication against GitHub /user endpoint."""
        if not self.is_authenticated:
            return {"authenticated": False, "login": None, "name": None}
        if self._verified_user is not None and use_cache:
            return self._verified_user

        data, status = self._get_json("/user", use_cache=use_cache)
        if status == 200 and isinstance(data, dict):
            self.rate_limit.authenticated = True
            self.rate_limit.authenticated_login = data.get("login")
            self._verified_user = {
                "authenticated": True,
                "login": data.get("login"),
                "name": data.get("name"),
            }
            return self._verified_user
        return {"authenticated": False, "login": None, "name": None}

    def effective_max_workers(self) -> int:
        """Scale down concurrency dynamically when Core quota drops below 100."""
        rem = self.rate_limit.core.remaining
        if rem is not None and rem < 100:
            return 1
        return max(1, self.config.max_workers)

    def has_sufficient_quota(self, resource: str = "core", min_remaining: int = 5) -> bool:
        """Return True if the specified rate-limit bucket has enough remaining quota."""
        bucket: RateLimitBucket = getattr(self.rate_limit, resource, self.rate_limit.core)
        if bucket.remaining is None:
            return True
        return bucket.remaining >= min_remaining

    def get_rate_limit(self, use_cache: bool = False) -> RateLimitInfo:
        """Fetch live core, search, and GraphQL rate limits from GitHub /rate_limit."""
        try:
            data, status = self._get_json("/rate_limit", use_cache=use_cache)
            if status == 200 and isinstance(data, dict):
                resources = data.get("resources", {})
                for key in ("core", "search", "graphql"):
                    res = resources.get(key, {})
                    bucket = RateLimitBucket(
                        limit=res.get("limit"),
                        remaining=res.get("remaining"),
                        reset_at=res.get("reset"),
                    )
                    setattr(self.rate_limit, key, bucket)
                self.rate_limit.authenticated = self.is_authenticated
                self.rate_limit.source = "rate_limit_api"
        except (AuthenticationError, RateLimitError):
            raise
        except GitHubAPIError as exc:
            logger.debug("Could not refresh rate limit: %s", exc)
        return self.rate_limit

    def get_authenticated_user(self, use_cache: bool = True) -> str | None:
        """Return the login of the authenticated token owner, if authenticated."""
        if not self.is_authenticated:
            return None
        try:
            info = self.verify_authentication(use_cache=use_cache)
            return info.get("login")
        except GitHubAPIError:
            return None

    def get_user_profile(self, username: str, use_cache: bool = True) -> dict[str, Any]:
        """Fetch a GitHub user's profile."""
        username = self._validate_owner(username)
        data, status = self._get_json(f"/users/{username}", use_cache=use_cache)
        if status == 404 or not data:
            raise UserNotFoundError(f"GitHub user '{username}' was not found.", status_code=404)
        return data

    def get_user_repos(
        self,
        username: str,
        include_forks: bool = True,
        max_pages: int = 5,
        use_cache: bool = True,
    ) -> PaginatedResult:
        """Fetch repositories for a user. Includes private repos if authenticated as that user."""
        username = self._validate_owner(username)
        auth_login = self.get_authenticated_user(use_cache=use_cache)
        if auth_login and auth_login.lower() == username.lower():
            endpoint = "/user/repos"
            params = {"affiliation": "owner", "sort": "updated", "direction": "desc"}
        else:
            endpoint = f"/users/{username}/repos"
            params = {"type": "owner", "sort": "updated", "direction": "desc"}

        result = self._get_paginated(endpoint, params=params, max_pages=max_pages, use_cache=use_cache)
        if not include_forks:
            result.items = [r for r in result.items if not r.get("fork", False)]
        return result

    def search_repositories(
        self, query: str, sort: str = "stars", per_page: int = 20, use_cache: bool = True
    ) -> dict[str, Any]:
        """Search GitHub repositories via /search/repositories (uses search rate-limit bucket)."""
        clean_q = (query or "").strip()
        if not clean_q:
            raise ValueError("Search query cannot be empty.")
        data, status = self._get_json(
            "/search/repositories",
            params={"q": clean_q, "sort": sort, "order": "desc", "per_page": min(max(per_page, 1), 100)},
            use_cache=use_cache,
            cache_namespace="search",
        )
        if status != 200 or not isinstance(data, dict):
            return {"total_count": 0, "items": []}
        return data

    def get_user_gists(self, username: str, max_pages: int = 1, use_cache: bool = True) -> PaginatedResult:
        """Fetch public gists created by a GitHub user."""
        username = self._validate_owner(username)
        return self._get_paginated(
            f"/users/{username}/gists",
            max_pages=max_pages,
            use_cache=use_cache,
        )

    def get_user_orgs(self, username: str, use_cache: bool = True) -> PaginatedResult:
        """Fetch public organization memberships for a GitHub user."""
        username = self._validate_owner(username)
        return self._get_paginated(
            f"/users/{username}/orgs",
            max_pages=2,
            use_cache=use_cache,
        )

    def get_public_events(self, username: str, max_pages: int = 2, use_cache: bool = True) -> PaginatedResult:
        """Fetch recent public events (push activity, etc.) for a user."""
        username = self._validate_owner(username)
        return self._get_paginated(
            f"/users/{username}/events/public",
            max_pages=max_pages,
            use_cache=use_cache,
        )

    def get_repo_commits(
        self,
        owner: str,
        repo: str,
        since_iso: str | None = None,
        until_iso: str | None = None,
        max_pages: int = 2,
        use_cache: bool = True,
    ) -> PaginatedResult:
        """Fetch bounded paginated commits for a repository."""
        owner, repo = self._validate_owner_repo(owner, repo)
        params: dict[str, Any] = {}
        if since_iso:
            params["since"] = since_iso
        if until_iso:
            params["until"] = until_iso
        return self._get_paginated(
            f"/repos/{owner}/{repo}/commits",
            params=params,
            max_pages=max_pages,
            use_cache=use_cache,
        )

    def get_repo_pulls(
        self,
        owner: str,
        repo: str,
        max_pages: int = 2,
        use_cache: bool = True,
    ) -> PaginatedResult:
        """Fetch paginated pull requests (strictly PRs via /pulls endpoint)."""
        owner, repo = self._validate_owner_repo(owner, repo)
        return self._get_paginated(
            f"/repos/{owner}/{repo}/pulls",
            params={"state": "all", "sort": "created", "direction": "desc"},
            max_pages=max_pages,
            use_cache=use_cache,
        )

    def get_repo_issues(
        self,
        owner: str,
        repo: str,
        max_pages: int = 2,
        use_cache: bool = True,
    ) -> PaginatedResult:
        """Fetch paginated issues, excluding pull requests."""
        owner, repo = self._validate_owner_repo(owner, repo)
        raw = self._get_paginated(
            f"/repos/{owner}/{repo}/issues",
            params={"state": "all", "sort": "created", "direction": "desc"},
            max_pages=max_pages,
            use_cache=use_cache,
        )
        raw.items = [item for item in raw.items if "pull_request" not in item]
        return raw

    def get_repo_releases(
        self, owner: str, repo: str, max_pages: int = 1, use_cache: bool = True
    ) -> PaginatedResult:
        """Fetch releases for a repository."""
        owner, repo = self._validate_owner_repo(owner, repo)
        return self._get_paginated(
            f"/repos/{owner}/{repo}/releases",
            max_pages=max_pages,
            use_cache=use_cache,
        )

    def get_repo_topics(self, owner: str, repo: str, use_cache: bool = True) -> list[str]:
        """Fetch topic tags assigned to a repository."""
        owner, repo = self._validate_owner_repo(owner, repo)
        data, status = self._get_json(f"/repos/{owner}/{repo}/topics", use_cache=use_cache)
        if status == 200 and isinstance(data, dict):
            return [str(t) for t in (data.get("names") or [])]
        return []

    def get_repo_weekly_commit_activity(
        self, owner: str, repo: str, use_cache: bool = True
    ) -> dict[str, Any]:
        """Fetch 52-week commit activity stats (/stats/commit_activity), handling HTTP 202."""
        owner, repo = self._validate_owner_repo(owner, repo)
        data, status = self._get_json(f"/repos/{owner}/{repo}/stats/commit_activity", use_cache=use_cache)
        if status == 202:
            return {"available": False, "pending": True, "weeks": []}
        if status == 200 and isinstance(data, list):
            return {"available": True, "pending": False, "weeks": data}
        return {"available": False, "pending": False, "weeks": []}

    def get_repo_languages(self, owner: str, repo: str, use_cache: bool = True) -> dict[str, int] | None:
        """Fetch byte counts per programming language for a repository."""
        owner, repo = self._validate_owner_repo(owner, repo)
        data, status = self._get_json(f"/repos/{owner}/{repo}/languages", use_cache=use_cache)
        if status != 200 or not isinstance(data, dict):
            return None
        return data

    def get_repo_contributors(
        self, owner: str, repo: str, max_pages: int = 2, use_cache: bool = True
    ) -> PaginatedResult:
        """Fetch contributors for a repository."""
        owner, repo = self._validate_owner_repo(owner, repo)
        return self._get_paginated(
            f"/repos/{owner}/{repo}/contributors",
            params={"anon": "false"},
            max_pages=max_pages,
            use_cache=use_cache,
        )

    def get_repo_health_signals(self, owner: str, repo: str, use_cache: bool = True) -> dict[str, Any]:
        """Inspect repository root contents and workflows for documentation, tests, and CI/CD."""
        owner, repo = self._validate_owner_repo(owner, repo)
        signals: dict[str, Any] = {
            "has_readme": None,
            "has_tests": None,
            "has_ci": None,
            "root_files": [],
            "workflow_files": [],
            "available": True,
        }
        contents, status = self._get_json(f"/repos/{owner}/{repo}/contents", use_cache=use_cache)
        if status == 404 or not isinstance(contents, list):
            signals["available"] = False
            return signals

        names = [str(item.get("name", "")).lower() for item in contents]
        signals["root_files"] = names
        signals["has_readme"] = any(n.startswith("readme") for n in names)
        signals["has_tests"] = any(
            n in {"tests", "test", "__tests__", "spec", "pytest.ini", "tox.ini", "vitest.config.ts", "jest.config.js"}
            or n.startswith("test_")
            for n in names
        )
        has_alt_ci = any(
            n in {".travis.yml", ".circleci", "jenkinsfile", ".gitlab-ci.yml", "azure-pipelines.yml"}
            for n in names
        )

        wf_data, wf_status = self._get_json(
            f"/repos/{owner}/{repo}/contents/.github/workflows", use_cache=use_cache
        )
        if wf_status == 200 and isinstance(wf_data, list):
            wf_names = [str(w.get("name", "")) for w in wf_data]
            signals["workflow_files"] = wf_names
            signals["has_ci"] = len(wf_names) > 0 or has_alt_ci
        else:
            signals["has_ci"] = has_alt_ci

        return signals

    def fetch_contribution_calendar(self, username: str, use_cache: bool = True) -> dict[str, Any]:
        """Fetch 1-year contribution calendar via GitHub GraphQL API (requires token)."""
        if not self.is_authenticated:
            return {
                "available": False,
                "reason": "GraphQL contribution calendar requires a GITHUB_TOKEN. "
                "Showing commit & public event activity instead.",
                "total_contributions": None,
                "days": [],
            }

        cache_id = f"graphql_contrib:{username.lower()}"
        if use_cache:
            cached = self.cache.get("graphql", cache_id)
            if cached is not None and cached.get("available"):
                return cached

        query = """
        query($login: String!) {
          user(login: $login) {
            contributionsCollection {
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    contributionCount
                    date
                    weekday
                  }
                }
              }
            }
          }
        }
        """
        resp = self._request(
            "POST",
            self.config.github_graphql_url,
            json_body={"query": query, "variables": {"login": username}},
        )
        if not resp.ok:
            return {
                "available": False,
                "reason": f"GraphQL API returned HTTP {resp.status_code}.",
                "total_contributions": None,
                "days": [],
            }
        payload = resp.json()
        if "errors" in payload:
            return {
                "available": False,
                "reason": payload["errors"][0].get("message", "GraphQL query error"),
                "total_contributions": None,
                "days": [],
            }
        cal = (
            payload.get("data", {})
            .get("user", {})
            .get("contributionsCollection", {})
            .get("contributionCalendar")
        )
        if not cal:
            return {"available": False, "reason": "No contribution data returned.", "total_contributions": None, "days": []}

        days = [
            day
            for week in cal.get("weeks", [])
            for day in week.get("contributionDays", [])
        ]
        result = {
            "available": True,
            "reason": None,
            "total_contributions": cal.get("totalContributions", 0),
            "days": days,
        }
        if use_cache:
            self.cache.set("graphql", cache_id, result)
        return result

    def fetch_pinned_repositories(self, username: str, use_cache: bool = True) -> dict[str, Any]:
        """Fetch up to 6 pinned repositories via GitHub GraphQL API (requires token)."""
        username = self._validate_owner(username)
        if not self.is_authenticated:
            return {"available": False, "items": []}
        cache_id = f"graphql_pinned:{username.lower()}"
        if use_cache:
            cached = self.cache.get("graphql", cache_id)
            if cached is not None and cached.get("available"):
                return cached
        query = """
        query($login: String!) {
          user(login: $login) {
            pinnedItems(first: 6, types: REPOSITORY) {
              nodes {
                ... on Repository {
                  name
                  stargazerCount
                  primaryLanguage { name }
                  url
                }
              }
            }
          }
        }
        """
        resp = self._request(
            "POST",
            self.config.github_graphql_url,
            json_body={"query": query, "variables": {"login": username}},
        )
        if not resp.ok:
            return {"available": False, "items": []}
        payload = resp.json()
        nodes = (
            payload.get("data", {})
            .get("user", {})
            .get("pinnedItems", {})
            .get("nodes", [])
        )
        result = {"available": True, "items": [n for n in nodes if isinstance(n, dict)]}
        if use_cache:
            self.cache.set("graphql", cache_id, result)
        return result

    def analyze_repositories_concurrently(
        self,
        owner: str,
        repos: list[dict[str, Any]],
        since_iso: str | None = None,
        until_iso: str | None = None,
        max_pages_per_repo: int = 2,
        include_deep_details: bool = True,
        skip_fork_deep_details: bool = False,
        use_cache: bool = True,
    ) -> dict[str, dict[str, Any]]:
        """Fetch repository metrics concurrently with controlled concurrency."""
        details: dict[str, dict[str, Any]] = {}

        def _fetch_one(repo_obj: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            name = repo_obj["name"]
            repo_owner = repo_obj.get("owner", {}).get("login", owner)
            if repo_obj.get("size") == 0:
                return name, {
                    "languages": {},
                    "commits": PaginatedResult(items=[], available=True, empty=True),
                    "pulls": PaginatedResult(items=[], available=True, empty=True),
                    "issues": PaginatedResult(items=[], available=True, empty=True),
                    "contributors": PaginatedResult(items=[], available=True, empty=True),
                    "health_signals": {"available": True, "has_readme": False, "has_tests": False, "has_ci": False},
                }
            languages = self.get_repo_languages(repo_owner, name, use_cache=use_cache)
            if not include_deep_details or (skip_fork_deep_details and repo_obj.get("fork")):
                return name, {
                    "languages": languages,
                    "commits": PaginatedResult(items=[], available=False, error="Lazy-loaded on demand"),
                    "pulls": PaginatedResult(items=[], available=False, error="Lazy-loaded on demand"),
                    "issues": PaginatedResult(items=[], available=False, error="Lazy-loaded on demand"),
                    "contributors": PaginatedResult(items=[], available=False, error="Lazy-loaded on demand"),
                    "health_signals": {"available": False},
                }

            commits = self.get_repo_commits(
                repo_owner, name, since_iso=since_iso, until_iso=until_iso,
                max_pages=max_pages_per_repo, use_cache=use_cache,
            )
            pulls = self.get_repo_pulls(
                repo_owner, name, max_pages=max_pages_per_repo, use_cache=use_cache
            )
            issues = self.get_repo_issues(
                repo_owner, name, max_pages=max_pages_per_repo, use_cache=use_cache
            )
            contributors = self.get_repo_contributors(
                repo_owner, name, max_pages=1, use_cache=use_cache
            )
            health_signals = self.get_repo_health_signals(repo_owner, name, use_cache=use_cache)
            return name, {
                "languages": languages,
                "commits": commits,
                "pulls": pulls,
                "issues": issues,
                "contributors": contributors,
                "health_signals": health_signals,
            }

        with ThreadPoolExecutor(max_workers=self.effective_max_workers()) as executor:
            futures = {executor.submit(_fetch_one, repo): repo["name"] for repo in repos}
            for future in as_completed(futures):
                repo_name = futures[future]
                try:
                    name, payload = future.result()
                    details[name] = payload
                except (AuthenticationError, RateLimitError):
                    raise
                except Exception as exc:
                    logger.warning("Error fetching details for %s: %s", repo_name, exc)
                    details[repo_name] = {
                        "languages": None,
                        "commits": PaginatedResult(available=False, error=str(exc)),
                        "pulls": PaginatedResult(available=False, error=str(exc)),
                        "issues": PaginatedResult(available=False, error=str(exc)),
                        "contributors": PaginatedResult(available=False, error=str(exc)),
                        "health_signals": {"available": False},
                    }
        return details
