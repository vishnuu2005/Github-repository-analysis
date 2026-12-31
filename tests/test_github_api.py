"""Tests for GitHub API integration, pagination, rate limits, and empty repos."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from services.github_api import AuthenticationError, GitHubClient, RateLimitError, UserNotFoundError


def _mock_response(status_code: int = 200, json_data=None, headers=None, links=None, text: str = ""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.headers = headers or {"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "59", "X-RateLimit-Reset": "1700000000"}
    resp.links = links or {}
    resp.text = text
    resp.json.return_value = json_data
    return resp


def test_get_user_profile_success(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(
        200,
        json_data={"login": "octocat", "public_repos": 8, "followers": 100},
    )
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    profile = client.get_user_profile("octocat", use_cache=False)
    assert profile["login"] == "octocat"
    assert profile["public_repos"] == 8
    assert client.rate_limit.remaining == 59


def test_get_user_profile_not_found(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(404, json_data={"message": "Not Found"})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    with pytest.raises(UserNotFoundError):
        client.get_user_profile("nonexistent-user-xyz", use_cache=False)


def test_rate_limit_error(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(
        403,
        headers={"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1800000000"},
        text="API rate limit exceeded",
    )
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    with pytest.raises(RateLimitError) as exc_info:
        client.get_user_profile("octocat", use_cache=False)
    assert exc_info.value.reset_timestamp == 1800000000


def test_pagination_across_multiple_pages(temp_cache):
    session = MagicMock()
    page1 = _mock_response(
        200,
        json_data=[{"id": 1, "name": "repo1"}],
        links={"next": {"url": "https://api.github.com/users/octocat/repos?page=2"}},
    )
    page2 = _mock_response(
        200,
        json_data=[{"id": 2, "name": "repo2"}],
        links={},
    )
    session.request.side_effect = [page1, page2]
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    result = client.get_user_repos("octocat", max_pages=5, use_cache=False)
    assert len(result.items) == 2
    assert result.pages_fetched == 2
    assert result.truncated is False


def test_empty_repository_commits_409(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(409, json_data={"message": "Git Repository is empty."})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    result = client.get_repo_commits("octocat", "empty-repo", use_cache=False)
    assert result.available is True
    assert result.empty is True
    assert result.items == []


def test_issues_exclude_pull_requests(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(
        200,
        json_data=[
            {"number": 1, "title": "Real issue", "state": "open"},
            {"number": 2, "title": "PR masquerading as issue", "state": "open", "pull_request": {"url": "..."}},
        ],
    )
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    result = client.get_repo_issues("octocat", "repo1", use_cache=False)
    assert len(result.items) == 1
    assert result.items[0]["number"] == 1


def test_authentication_error_401(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(401, json_data={"message": "Bad credentials"})
    client = GitHubClient(token="ghp_badtoken123", cache=temp_cache, session=session)
    with pytest.raises(AuthenticationError):
        client.verify_authentication(use_cache=False)


def test_verify_authentication_passes_bearer_header(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data={"login": "vishnuu2005", "name": "Vishnu"})
    client = GitHubClient(token="ghp_validtoken123", cache=temp_cache, session=session)
    info = client.verify_authentication(use_cache=False)
    assert info["authenticated"] is True
    assert info["login"] == "vishnuu2005"
    called_headers = session.request.call_args.kwargs["headers"]
    assert called_headers["Authorization"] == "Bearer ghp_validtoken123"


def test_secondary_rate_limit_429_retries_with_retry_after(temp_cache, monkeypatch):
    monkeypatch.setattr("services.github_api.time.sleep", lambda _: None)
    session = MagicMock()
    r429 = _mock_response(
        429,
        headers={"Retry-After": "1", "X-RateLimit-Limit": "5000", "X-RateLimit-Remaining": "4999"},
        text="You have exceeded a secondary rate limit",
    )
    r200 = _mock_response(200, json_data={"login": "vishnuu2005"})
    session.request.side_effect = [r429, r200]
    client = GitHubClient(token="ghp_validtoken123", cache=temp_cache, session=session)
    profile = client.get_user_profile("vishnuu2005", use_cache=False)
    assert profile["login"] == "vishnuu2005"
    assert session.request.call_count == 2


def test_independent_core_search_graphql_rate_limits(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(
        200,
        json_data={
            "resources": {
                "core": {"limit": 5000, "remaining": 4950, "reset": 1800000000},
                "search": {"limit": 30, "remaining": 29, "reset": 1800000100},
                "graphql": {"limit": 5000, "remaining": 4999, "reset": 1800000200},
            }
        },
    )
    client = GitHubClient(token="ghp_validtoken123", cache=temp_cache, session=session)
    rl = client.get_rate_limit(use_cache=False)
    assert rl.core.limit == 5000
    assert rl.core.remaining == 4950
    assert rl.search.limit == 30
    assert rl.search.remaining == 29
    assert rl.graphql.limit == 5000
    assert rl.graphql.remaining == 4999


def test_empty_size_zero_repo_skips_network_calls(temp_cache):
    session = MagicMock()
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    details = client.analyze_repositories_concurrently(
        "octocat", [{"name": "empty-zero", "size": 0}], use_cache=False
    )
    assert session.request.call_count == 0
    assert details["empty-zero"]["commits"].empty is True
    assert details["empty-zero"]["languages"] == {}


def test_api_request_and_cache_hit_counters(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data={"login": "octocat"})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    client.get_user_profile("octocat", use_cache=True)
    client.get_user_profile("octocat", use_cache=True)
    assert client.api_requests_made == 1
    assert client.cache_hits == 1


def test_default_session_configures_http_pool_adapter(temp_cache):
    client = GitHubClient(token=None, cache=temp_cache)
    adapter = client.session.get_adapter("https://api.github.com")
    assert adapter._pool_maxsize == 10


def test_parse_retry_after_supports_int_and_http_date():
    assert GitHubClient._parse_retry_after("7", 0) == 7.0
    assert GitHubClient._parse_retry_after("999", 0) == 15.0
    assert GitHubClient._parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT", 0) == 1.0
    assert GitHubClient._parse_retry_after(None, 2) == 8.0


def test_rate_limit_bucket_remaining_pct_and_reset():
    import time as _time

    from services.github_api import RateLimitBucket

    bucket = RateLimitBucket(limit=5000, remaining=1000, reset_at=int(_time.time()) + 120)
    assert bucket.remaining_pct == 20.0
    assert 100 <= bucket.seconds_until_reset <= 125


def test_has_sufficient_quota_checks_bucket(temp_cache):
    from services.github_api import RateLimitBucket

    client = GitHubClient(token=None, cache=temp_cache)
    assert client.has_sufficient_quota("core", 5) is True
    client.rate_limit.core = RateLimitBucket(limit=60, remaining=2)
    assert client.has_sufficient_quota("core", 5) is False


def test_get_user_orgs(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data=[{"login": "my-org"}])
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    orgs = client.get_user_orgs("octocat", use_cache=False)
    assert len(orgs.items) == 1
    assert orgs.items[0]["login"] == "my-org"


def test_get_repo_releases(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data=[{"tag_name": "v1.0.0"}])
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    releases = client.get_repo_releases("octocat", "demo", use_cache=False)
    assert releases.items[0]["tag_name"] == "v1.0.0"


def test_search_repositories(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(
        200,
        json_data={"total_count": 1, "items": [{"full_name": "vishnuu2005/Github-repository-analysis"}]},
        headers={"X-RateLimit-Resource": "search", "X-RateLimit-Limit": "30", "X-RateLimit-Remaining": "29"},
    )
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    res = client.search_repositories("user:vishnuu2005", use_cache=False)
    assert res["total_count"] == 1
    assert client.rate_limit.search.remaining == 29


def test_202_accepted_returns_pending_result_without_caching(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(202, json_data={})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    res = client.get_repo_contributors("octocat", "demo", use_cache=True)
    assert res.available is False
    assert "202" in (res.error or "")


def test_non_list_paginated_payload_handled_safely(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data={"message": "unexpected dict"})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    res = client.get_repo_contributors("octocat", "demo", use_cache=False)
    assert res.available is False
    assert res.items == []


def test_cache_purges_stale_error_payloads(temp_cache):
    temp_cache.set("rest", "bad_entry", {"data": {"message": "rate limit"}, "status": 403})
    temp_cache.set("rest", "good_entry", {"data": {"login": "octocat"}, "status": 200})
    removed = temp_cache.purge_stale_errors()
    assert removed >= 1
    assert temp_cache.get("rest", "bad_entry") is None
    assert temp_cache.get("rest", "good_entry") == {"data": {"login": "octocat"}, "status": 200}


def test_5xx_retries_with_exponential_backoff_and_succeeds(temp_cache, monkeypatch):
    monkeypatch.setattr("services.github_api.time.sleep", lambda _: None)
    session = MagicMock()
    r502 = _mock_response(502, text="Bad Gateway")
    r200 = _mock_response(200, json_data={"login": "octocat"})
    session.request.side_effect = [r502, r200]
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    profile = client.get_user_profile("octocat", use_cache=False)
    assert profile["login"] == "octocat"
    assert session.request.call_count == 2


def test_403_permission_error_is_not_misclassified_as_rate_limit(temp_cache):
    from services.github_api import GitHubAPIError

    session = MagicMock()
    session.request.return_value = _mock_response(
        403,
        headers={"X-RateLimit-Limit": "5000", "X-RateLimit-Remaining": "4990"},
        json_data={"message": "Resource not accessible by integration"},
        text="Resource not accessible by integration",
    )
    client = GitHubClient(token="ghp_test1234567890", cache=temp_cache, session=session)
    with pytest.raises(GitHubAPIError) as exc_info:
        client.get_user_profile("octocat", use_cache=False)
    assert not isinstance(exc_info.value, RateLimitError)
    assert exc_info.value.status_code == 403


def test_graphql_contribution_calendar_auth_and_error_paths(temp_cache):
    unauth_client = GitHubClient(token=None, cache=temp_cache)
    res_unauth = unauth_client.fetch_contribution_calendar("octocat", use_cache=False)
    assert res_unauth["available"] is False

    session = MagicMock()
    session.request.return_value = _mock_response(
        200,
        json_data={
            "data": {
                "user": {
                    "contributionsCollection": {
                        "contributionCalendar": {
                            "totalContributions": 12,
                            "weeks": [{"contributionDays": [{"contributionCount": 12, "date": "2026-01-01", "weekday": 4}]}],
                        }
                    }
                }
            }
        },
    )
    auth_client = GitHubClient(token="ghp_valid1234567890", cache=temp_cache, session=session)
    res_ok = auth_client.fetch_contribution_calendar("octocat", use_cache=False)
    assert res_ok["available"] is True
    assert res_ok["total_contributions"] == 12


def test_effective_max_workers_throttles_when_low_quota(temp_cache):
    from services.github_api import RateLimitBucket

    client = GitHubClient(token=None, cache=temp_cache)
    client.rate_limit.core = RateLimitBucket(limit=5000, remaining=40)
    assert client.effective_max_workers() == 1
    client.rate_limit.core = RateLimitBucket(limit=5000, remaining=4000)
    assert client.effective_max_workers() >= 1


def test_conditional_etag_304_reuses_cached_data(temp_cache):
    session = MagicMock()
    r200 = _mock_response(200, json_data={"login": "octocat"}, headers={"ETag": '"abc"', "X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "59"})
    r304 = _mock_response(304, json_data=None, headers={"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "59"})
    session.request.side_effect = [r200, r304]

    client = GitHubClient(token=None, cache=temp_cache, session=session)
    data1, status1, from_etag1 = client.get_with_etag("/users/octocat")
    data2, status2, from_etag2 = client.get_with_etag("/users/octocat")
    assert (status1, from_etag1, data1["login"]) == (200, False, "octocat")
    assert (status2, from_etag2, data2["login"]) == (200, True, "octocat")


def test_skip_fork_deep_details_saves_api_calls(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data={"Python": 100})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    details = client.analyze_repositories_concurrently(
        "octocat",
        [{"name": "forked-lib", "size": 50, "fork": True}],
        skip_fork_deep_details=True,
        use_cache=False,
    )
    assert session.request.call_count == 1
    assert details["forked-lib"]["languages"] == {"Python": 100}
    assert details["forked-lib"]["commits"].available is False


def test_github_client_context_manager_closes_owned_session(temp_cache):
    with GitHubClient(token=None, cache=temp_cache) as client:
        assert client._owns_session is True


def test_fetch_pinned_repositories_graphql(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(
        200,
        json_data={"data": {"user": {"pinnedItems": {"nodes": [{"name": "RepoPulse", "stargazerCount": 25}]}}}},
    )
    client = GitHubClient(token="ghp_validtoken123", cache=temp_cache, session=session)
    pinned = client.fetch_pinned_repositories("vishnuu2005", use_cache=False)
    assert pinned["available"] is True
    assert pinned["items"][0]["name"] == "RepoPulse"


def test_get_repo_topics(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data={"names": ["python", "streamlit"]})
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    topics = client.get_repo_topics("vishnuu2005", "RepoPulse", use_cache=False)
    assert topics == ["python", "streamlit"]


def test_get_repo_weekly_commit_activity_202_and_200(temp_cache):
    session = MagicMock()
    session.request.side_effect = [
        _mock_response(202, json_data={}),
        _mock_response(200, json_data=[{"week": 1700000000, "total": 5}]),
    ]
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    pending = client.get_repo_weekly_commit_activity("octocat", "demo", use_cache=False)
    ready = client.get_repo_weekly_commit_activity("octocat", "demo", use_cache=False)
    assert pending["pending"] is True
    assert ready["available"] is True and ready["weeks"][0]["total"] == 5


def test_get_user_gists(temp_cache):
    session = MagicMock()
    session.request.return_value = _mock_response(200, json_data=[{"id": "g1", "description": "Snippet"}])
    client = GitHubClient(token=None, cache=temp_cache, session=session)
    gists = client.get_user_gists("octocat", use_cache=False)
    assert len(gists.items) == 1
    assert gists.items[0]["id"] == "g1"
