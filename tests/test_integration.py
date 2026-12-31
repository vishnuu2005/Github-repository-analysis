"""End-to-end integration test for RepoPulse analysis and report export pipeline."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from services.analytics_orchestrator import run_full_analysis
from services.report_generator import generate_json_report, generate_markdown_report


def _resp(status: int, data):
    m = MagicMock()
    m.status_code = status
    m.ok = 200 <= status < 300
    m.headers = {"X-RateLimit-Limit": "5000", "X-RateLimit-Remaining": "4990", "X-RateLimit-Reset": "1800000000"}
    m.links = {}
    m.text = ""
    m.json.return_value = data
    return m


def test_full_pipeline_mocked_integration(monkeypatch, temp_cache):
    monkeypatch.setattr("services.analytics_orchestrator.SQLiteCache", lambda: temp_cache)

    def fake_request(method, url, **kwargs):
        if url.endswith("/users/vishnuu2005"):
            return _resp(200, {"login": "vishnuu2005", "name": "Vishnu", "public_repos": 1, "followers": 10, "following": 5, "created_at": "2022-01-01T00:00:00Z"})
        if "/users/vishnuu2005/repos" in url:
            return _resp(200, [{"name": "RepoPulse", "full_name": "vishnuu2005/RepoPulse", "size": 120, "stargazers_count": 15, "forks_count": 3, "language": "Python", "pushed_at": "2026-12-01T00:00:00Z", "license": {"spdx_id": "MIT"}, "topics": ["python"], "owner": {"login": "vishnuu2005"}}])
        if url.endswith("/languages"):
            return _resp(200, {"Python": 10000})
        if "/commits" in url:
            return _resp(200, [{"sha": "c1", "commit": {"author": {"name": "Vishnu", "date": "2026-12-01T10:00:00Z"}, "message": "feat: init"}, "author": {"login": "vishnuu2005"}}])
        if "/pulls" in url:
            return _resp(200, [{"number": 1, "title": "feat: init", "state": "closed", "created_at": "2026-12-01T09:00:00Z", "merged_at": "2026-12-01T10:00:00Z", "user": {"login": "vishnuu2005"}}])
        if "/issues" in url:
            return _resp(200, [{"number": 2, "state": "closed", "created_at": "2026-12-01T08:00:00Z", "closed_at": "2026-12-01T09:00:00Z"}])
        if "/contributors" in url:
            return _resp(200, [{"login": "vishnuu2005", "contributions": 10}])
        if url.endswith("/contents"):
            return _resp(200, [{"name": "README.md"}, {"name": "tests"}])
        if url.endswith("/contents/.github/workflows"):
            return _resp(200, [{"name": "ci.yml"}])
        if "/rate_limit" in url:
            return _resp(200, {"resources": {"core": {"limit": 60, "remaining": 50}, "search": {"limit": 10, "remaining": 10}, "graphql": {"limit": 0, "remaining": 0}}})
        return _resp(200, [])

    monkeypatch.setattr("requests.Session.request", lambda self, method, url, **kw: fake_request(method, url, **kw))
    bundle = run_full_analysis("vishnuu2005", use_cache=False)
    assert bundle["username"] == "vishnuu2005"
    assert bundle["commit_summary"]["total_commits"] == 1
    assert bundle["pr_summary"]["merged_prs"] == 1
    assert bundle["issue_summary"]["closed_issues"] == 1
    assert bundle["health_results"][0]["total_score"] >= 80
    exported = json.loads(generate_json_report(bundle).decode("utf-8"))
    assert exported["summary_metrics"]["total_stars"] == 15
    assert b"RepoPulse" in generate_markdown_report(bundle)
