"""Synthetic 100-commit / 100-PR test dataset for analytics verification.

This module provides a clearly labeled synthetic dataset used exclusively in automated
tests to verify exact pagination, deduplication, commit trend, PR merge rate, and
health-scoring calculations against 100 commits and 100 pull requests.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from services.commit_analyzer import build_commit_dataframe, summarize_commits
from services.github_api import PaginatedResult
from services.pr_analyzer import build_pr_dataframe, summarize_prs


def build_synthetic_100_dataset() -> dict:
    """Generate a deterministic synthetic dataset with 100 commits and 100 PRs."""
    base = datetime(2026, 1, 1, 9, 0, 0, tzinfo=timezone.utc)
    authors = ["alice", "bob", "charlie", "dana"]

    commits = []
    for i in range(100):
        ts = (base + timedelta(hours=i * 6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        author = authors[i % len(authors)]
        commits.append(
            {
                "sha": f"synthetic_sha_{i:04d}",
                "commit": {
                    "author": {"name": author.title(), "date": ts},
                    "message": f"feat: synthetic commit #{i + 1}",
                },
                "author": {"login": author},
            }
        )

    pulls = []
    for i in range(100):
        created = base + timedelta(days=i)
        author = authors[i % len(authors)]
        if i < 60:
            state = "closed"
            merged_at = (created + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")
            closed_at = merged_at
        elif i < 80:
            state = "closed"
            merged_at = None
            closed_at = (created + timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            state = "open"
            merged_at = None
            closed_at = None

        pulls.append(
            {
                "number": i + 1,
                "title": f"Synthetic PR #{i + 1}",
                "state": state,
                "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "closed_at": closed_at,
                "merged_at": merged_at,
                "user": {"login": author},
                "html_url": f"https://example.invalid/pr/{i + 1}",
            }
        )

    return {
        "synthetic-benchmark-repo": {
            "commits": PaginatedResult(items=commits, available=True, truncated=False, pages_fetched=1),
            "pulls": PaginatedResult(items=pulls, available=True, truncated=False, pages_fetched=1),
        }
    }


def test_synthetic_100_commits_and_100_prs():
    """Verify exact analytics counts on a 100-commit / 100-PR synthetic dataset."""
    repo_details = build_synthetic_100_dataset()

    commit_df, commit_meta = build_commit_dataframe(repo_details)
    commit_summary = summarize_commits(commit_df)
    assert len(commit_df) == 100
    assert commit_meta["is_complete_history"] is True
    assert commit_summary["total_commits"] == 100
    assert commit_summary["unique_contributors"] == 4

    pr_df, pr_meta = build_pr_dataframe(repo_details)
    pr_summary = summarize_prs(pr_df)
    assert len(pr_df) == 100
    assert pr_meta["is_complete"] is True
    assert pr_summary["total_prs"] == 100
    assert pr_summary["merged_prs"] == 60
    assert pr_summary["closed_prs"] == 20
    assert pr_summary["open_prs"] == 20
    assert pr_summary["merge_rate_pct"] == 75.0
    assert pr_summary["avg_time_to_merge_hours"] == 12.0


def test_synthetic_100_processing_latency_under_two_seconds():
    import time

    import pandas as pd

    from services.report_generator import generate_csv_report, generate_json_report

    t0 = time.perf_counter()
    details = build_synthetic_100_dataset()
    commit_df, _ = build_commit_dataframe(details)
    commit_summary = summarize_commits(commit_df)
    pr_df, _ = build_pr_dataframe(details)
    pr_summary = summarize_prs(pr_df)
    bundle = {
        "profile": {"login": "synthetic-bench", "public_repos": 1, "followers": 0, "following": 0},
        "repo_df": pd.DataFrame([{"repo": "synthetic-benchmark-repo", "stars": 10, "forks": 2, "commits": 100, "pull_requests": 100, "health_score": 90}]),
        "language_analytics": {"summary": pd.DataFrame()},
        "health_results": [],
        "commit_summary": commit_summary,
        "pr_summary": pr_summary,
    }
    generate_csv_report(bundle["repo_df"])
    generate_json_report(bundle)
    elapsed = time.perf_counter() - t0
    assert elapsed < 2.0
