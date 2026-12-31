"""Tests for commit, PR, language, and repository health analyzers."""

from __future__ import annotations

from datetime import datetime, timezone

from services.commit_analyzer import build_commit_dataframe, summarize_commits
from services.github_api import PaginatedResult
from services.health_analyzer import assess_repository_health
from services.language_analyzer import analyze_languages
from services.pr_analyzer import build_pr_dataframe, summarize_prs


def test_commit_deduplication_and_summary():
    repo_details = {
        "demo": {
            "commits": PaginatedResult(
                items=[
                    {
                        "sha": "abc123",
                        "commit": {"author": {"name": "Alice", "date": "2026-01-10T10:00:00Z"}, "message": "init"},
                        "author": {"login": "alice"},
                    },
                    {
                        "sha": "abc123",  # Duplicate SHA should be ignored
                        "commit": {"author": {"name": "Alice", "date": "2026-01-10T10:00:00Z"}, "message": "init"},
                        "author": {"login": "alice"},
                    },
                    {
                        "sha": "def456",
                        "commit": {"author": {"name": "Bob", "date": "2026-01-11T14:00:00Z"}, "message": "feat"},
                        "author": {"login": "bob"},
                    },
                ],
                available=True,
            )
        }
    }
    df, meta = build_commit_dataframe(repo_details)
    assert len(df) == 2
    assert meta["is_complete_history"] is True
    summary = summarize_commits(df)
    assert summary["total_commits"] == 2
    assert summary["unique_contributors"] == 2
    assert summary["active_days"] == 2


def test_compute_bus_factor():
    import pandas as pd

    from services.commit_analyzer import compute_bus_factor

    df = pd.DataFrame([{"contributor": "a", "commits": 80}, {"contributor": "b", "commits": 20}])
    res = compute_bus_factor(df)
    assert res["bus_factor"] == 1
    assert res["top_contributor_share_pct"] == 80.0


def test_compute_commit_streaks():
    from datetime import date

    from services.commit_analyzer import compute_commit_streaks

    days = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3), date(2026, 1, 6), date(2026, 1, 7)]
    res = compute_commit_streaks(days, reference_date=date(2026, 1, 7))
    assert res["longest_streak_days"] == 3
    assert res["current_streak_days"] == 2


def test_conventional_commit_classification():
    from services.commit_analyzer import classify_commit_type

    assert classify_commit_type("feat(api): add pagination") == "feat"
    assert classify_commit_type("fix!: urgent patch") == "fix"
    assert classify_commit_type("Update README") == "other"


def test_commit_handles_null_author_fields():
    repo_details = {
        "demo": {
            "commits": PaginatedResult(
                items=[
                    {
                        "sha": "null1",
                        "commit": {"author": {"name": "", "date": "2026-01-10T10:00:00Z"}, "message": "x"},
                        "author": {"login": None},
                    }
                ],
                available=True,
            )
        }
    }
    df, _ = build_commit_dataframe(repo_details)
    assert df.iloc[0]["contributor"] == "Unknown"


def test_pr_statistics_and_merge_rate():
    repo_details = {
        "demo": {
            "pulls": PaginatedResult(
                items=[
                    {
                        "number": 1,
                        "title": "Merged PR",
                        "state": "closed",
                        "created_at": "2026-01-01T00:00:00Z",
                        "closed_at": "2026-01-01T10:00:00Z",
                        "merged_at": "2026-01-01T10:00:00Z",
                        "user": {"login": "alice"},
                    },
                    {
                        "number": 2,
                        "title": "Closed unmerged PR",
                        "state": "closed",
                        "created_at": "2026-01-02T00:00:00Z",
                        "closed_at": "2026-01-02T05:00:00Z",
                        "merged_at": None,
                        "user": {"login": "bob"},
                    },
                    {
                        "number": 3,
                        "title": "Open PR",
                        "state": "open",
                        "created_at": "2026-01-03T00:00:00Z",
                        "closed_at": None,
                        "merged_at": None,
                        "user": {"login": "alice"},
                    },
                ],
                available=True,
            )
        }
    }
    df, _ = build_pr_dataframe(repo_details)
    summary = summarize_prs(df)
    assert summary["total_prs"] == 3
    assert summary["merged_prs"] == 1
    assert summary["closed_prs"] == 1
    assert summary["open_prs"] == 1
    assert summary["merge_rate_pct"] == 50.0
    assert summary["avg_time_to_merge_hours"] == 10.0


def test_pr_handles_null_user_and_clock_skew():
    repo_details = {
        "demo": {
            "pulls": PaginatedResult(
                items=[
                    {
                        "number": 10,
                        "title": None,
                        "state": "closed",
                        "created_at": "2026-01-02T10:00:00Z",
                        "closed_at": "2026-01-02T09:00:00Z",
                        "merged_at": "2026-01-02T09:00:00Z",
                        "user": {"login": None},
                    }
                ],
                available=True,
            )
        }
    }
    df, _ = build_pr_dataframe(repo_details)
    assert df.iloc[0]["author"] == "Unknown"
    assert df.iloc[0]["time_to_merge_hours"] == 0.0


def test_pr_percentiles_and_draft_count():
    repo_details = {
        "demo": {
            "pulls": PaginatedResult(
                items=[
                    {"number": 1, "state": "closed", "created_at": "2026-01-01T00:00:00Z", "merged_at": "2026-01-01T02:00:00Z", "user": {"login": "a"}},
                    {"number": 2, "state": "closed", "created_at": "2026-01-01T00:00:00Z", "merged_at": "2026-01-01T06:00:00Z", "user": {"login": "a"}},
                    {"number": 3, "state": "open", "draft": True, "created_at": "2026-01-02T00:00:00Z", "user": {"login": "b"}},
                ],
                available=True,
            )
        }
    }
    df, _ = build_pr_dataframe(repo_details)
    summary = summarize_prs(df)
    assert summary["median_time_to_merge_hours"] == 4.0
    assert summary["p90_time_to_merge_hours"] >= 5.0
    assert summary["draft_prs"] == 1


def test_pr_merge_rate_none_when_all_open():
    repo_details = {
        "demo": {
            "pulls": PaginatedResult(
                items=[
                    {
                        "number": 1,
                        "title": "Only Open",
                        "state": "open",
                        "created_at": "2026-01-01T00:00:00Z",
                        "user": {"login": "alice"},
                    }
                ],
                available=True,
            )
        }
    }
    df, _ = build_pr_dataframe(repo_details)
    summary = summarize_prs(df)
    assert summary["merge_rate_pct"] is None


def test_format_repo_row_includes_topics_and_archived():
    from services.analytics_orchestrator import _format_repo_row

    row = _format_repo_row(
        {"name": "demo", "archived": True, "topics": ["python", "analytics"]},
        {},
        {"total_score": 70, "grade": "Good"},
    )
    assert row["archived"] is True
    assert row["topics"] == "python, analytics"


def test_issue_analyzer_resolution_and_close_time():
    from services.issue_analyzer import build_issue_dataframe, summarize_issues

    details = {
        "demo": {
            "issues": PaginatedResult(
                items=[
                    {"number": 1, "state": "closed", "created_at": "2026-01-01T00:00:00Z", "closed_at": "2026-01-01T06:00:00Z", "labels": [{"name": "bug"}]},
                    {"number": 2, "state": "open", "created_at": "2026-01-02T00:00:00Z", "labels": []},
                ],
                available=True,
            )
        }
    }
    df, _ = build_issue_dataframe(details)
    summary = summarize_issues(df)
    assert summary["total_issues"] == 2
    assert summary["resolution_rate_pct"] == 50.0
    assert summary["avg_time_to_close_hours"] == 6.0


def test_language_analysis():
    repos = [{"name": "r1", "language": "Python"}, {"name": "r2", "language": "TypeScript"}]
    details = {
        "r1": {"languages": {"Python": 8000, "Shell": 2000}},
        "r2": {"languages": {"TypeScript": 10000}},
    }
    res = analyze_languages(repos, details)
    assert res["total_bytes"] == 20000
    assert res["language_count"] == 3
    assert res["top_language"] in {"TypeScript", "Python"}


def test_language_analysis_distinguishes_empty_dict_from_unavailable():
    repos = [{"name": "docs-only", "language": None}, {"name": "no-access", "language": "Python"}]
    details = {"docs-only": {"languages": {}}, "no-access": {"languages": None}}
    res = analyze_languages(repos, details)
    assert res["unavailable_repos"] == ["no-access"]


def test_orchestrator_returns_issue_and_adoption_fields(monkeypatch, temp_cache):
    from services.analytics_orchestrator import run_full_analysis

    monkeypatch.setattr("services.analytics_orchestrator.SQLiteCache", lambda: temp_cache)
    monkeypatch.setattr("services.github_api.GitHubClient.verify_authentication", lambda self, use_cache=True: {"authenticated": False, "login": None})
    monkeypatch.setattr("services.github_api.GitHubClient.get_user_profile", lambda self, u, use_cache=True: {"login": u, "public_repos": 1, "followers": 0, "following": 0})
    monkeypatch.setattr("services.github_api.GitHubClient.get_user_repos", lambda self, u, include_forks=True, max_pages=5, use_cache=True: PaginatedResult(items=[{"name": "r1", "size": 0, "stargazers_count": 1, "forks_count": 0}], available=True))
    monkeypatch.setattr("services.github_api.GitHubClient.get_public_events", lambda self, u, max_pages=2, use_cache=True: PaginatedResult(items=[], available=True))
    monkeypatch.setattr("services.github_api.GitHubClient.get_user_orgs", lambda self, u, use_cache=True: PaginatedResult(items=[], available=True))
    monkeypatch.setattr("services.github_api.GitHubClient.fetch_contribution_calendar", lambda self, u, use_cache=True: {"available": False, "days": []})
    monkeypatch.setattr("services.github_api.GitHubClient.get_rate_limit", lambda self, use_cache=False: type("RL", (), {"to_dict": lambda s: {}})())

    bundle = run_full_analysis("octocat", use_cache=False)
    assert "issue_summary" in bundle
    assert "portfolio_adoption" in bundle
    assert "orgs" in bundle


def test_compute_portfolio_adoption():
    from services.health_analyzer import compute_portfolio_adoption

    sample = [
        {
            "breakdown": {
                "documentation": {"score": 17},
                "license": {"score": 15},
                "test_configuration": {"score": 10},
                "cicd_configuration": {"score": 0},
            }
        }
    ]
    res = compute_portfolio_adoption(sample)
    assert res["docs_pct"] == 100.0
    assert res["cicd_pct"] == 0.0


def test_repository_health_scoring_and_unavailable():
    repo = {
        "name": "healthy-repo",
        "description": "A well-maintained project",
        "homepage": "https://example.com",
        "license": {"spdx_id": "MIT", "name": "MIT License"},
        "pushed_at": "2026-01-15T00:00:00Z",
        "has_issues": True,
    }
    detail = {
        "issues": PaginatedResult(items=[{"state": "closed"}], available=True),
        "pulls": PaginatedResult(items=[{"state": "closed", "merged_at": "2026-01-10T00:00:00Z"}], available=True),
        "health_signals": {"available": True, "has_readme": True, "has_tests": True, "has_ci": True},
    }
    ref = datetime(2026, 1, 20, tzinfo=timezone.utc)
    health = assess_repository_health(repo, detail, reference_time=ref)
    assert health["total_score"] == 100
    assert health["grade"] == "Excellent"
    assert health["unavailable_checks"] == []

    # Archived repo should not suggest archiving again
    archived_repo = {**repo, "archived": True, "pushed_at": "2020-01-01T00:00:00Z"}
    archived_health = assess_repository_health(archived_repo, detail, reference_time=ref)
    assert archived_health["is_archived"] is True
    assert not any("archive" in s.lower() for s in archived_health["suggestions"])

    # Test unavailable signals
    detail_unavail = {"issues": PaginatedResult(available=False), "pulls": PaginatedResult(available=False)}
    health_unavail = assess_repository_health({"name": "partial"}, detail_unavail, reference_time=ref)
    assert len(health_unavail["unavailable_checks"]) >= 3


def test_health_weights_sum_to_100_and_grade_boundaries():
    from services.health_analyzer import HEALTH_WEIGHTS

    assert sum(HEALTH_WEIGHTS.values()) == 100
    ref = datetime(2026, 1, 20, tzinfo=timezone.utc)
    base_detail = {
        "issues": PaginatedResult(items=[], available=True),
        "pulls": PaginatedResult(items=[], available=True),
        "health_signals": {"available": True, "has_readme": False, "has_tests": False, "has_ci": False},
    }
    low = assess_repository_health({"name": "low", "has_issues": False, "pushed_at": "2020-01-01T00:00:00Z"}, base_detail, reference_time=ref)
    assert low["grade"] == "Needs Attention"
    assert low["breakdown"]["issue_management"]["score"] == 8


def test_commit_heatmap_shape_and_weekday_order():
    details = {
        "r": {
            "commits": PaginatedResult(
                items=[
                    {"sha": "s1", "commit": {"author": {"name": "a", "date": "2026-01-05T08:00:00Z"}, "message": "feat: x"}},
                    {"sha": "s2", "commit": {"author": {"name": "a", "date": "2026-01-11T22:00:00Z"}, "message": "fix: y"}},
                ],
                available=True,
            )
        }
    }
    df, _ = build_commit_dataframe(details)
    summary = summarize_commits(df)
    assert summary["heatmap"].shape == (7, 24)
    assert list(summary["heatmap"].index)[0] == "Monday"
    assert list(summary["heatmap"].index)[-1] == "Sunday"


def test_pr_contributor_stats_and_monthly_trends():
    details = {
        "r": {
            "pulls": PaginatedResult(
                items=[
                    {"number": 1, "state": "closed", "created_at": "2026-01-01T00:00:00Z", "merged_at": "2026-01-01T04:00:00Z", "user": {"login": "alice"}},
                    {"number": 2, "state": "closed", "created_at": "2026-01-05T00:00:00Z", "merged_at": None, "user": {"login": "alice"}},
                    {"number": 3, "state": "open", "created_at": "2026-02-01T00:00:00Z", "user": {"login": "bob"}},
                ],
                available=True,
            )
        }
    }
    df, _ = build_pr_dataframe(details)
    summary = summarize_prs(df)
    alice_row = summary["by_contributor"][summary["by_contributor"]["author"] == "alice"].iloc[0]
    assert alice_row["total_prs"] == 2
    assert alice_row["merge_rate_pct"] == 50.0
    assert len(summary["monthly_trends"]) == 2


def test_language_analyzer_empty_portfolio_and_per_repo_shares():
    res_empty = analyze_languages([], {})
    assert res_empty["total_bytes"] == 0
    assert res_empty["top_language"] is None

    res = analyze_languages(
        [{"name": "app", "language": "Python"}],
        {"app": {"languages": {"Python": 750, "HTML": 250}}},
    )
    assert round(res["per_repo"]["share_pct"].sum(), 1) == 100.0


def test_vectorized_commit_columns_match_expected_fields():
    details = {
        "r": {
            "commits": PaginatedResult(
                items=[{"sha": "v1", "commit": {"author": {"name": "A", "date": "2026-03-04T15:30:00Z"}, "message": "perf: vectorize"}}],
                available=True,
            )
        }
    }
    df, _ = build_commit_dataframe(details)
    assert df.iloc[0]["month"] == "2026-03"
    assert df.iloc[0]["weekday"] == "Wednesday"
    assert int(df.iloc[0]["hour"]) == 15


def test_pr_dataframe_month_column_vectorized():
    details = {
        "r": {
            "pulls": PaginatedResult(
                items=[{"number": 7, "state": "open", "created_at": "2026-05-19T11:00:00Z", "user": {"login": "dev"}}],
                available=True,
            )
        }
    }
    df, _ = build_pr_dataframe(details)
    assert df.iloc[0]["month"] == "2026-05"
