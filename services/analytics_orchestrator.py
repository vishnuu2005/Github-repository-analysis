"""Orchestrates full GitHub account and repository analysis for RepoPulse."""

from __future__ import annotations

from datetime import date, datetime, timezone
from datetime import time as dt_time
from typing import Any

import pandas as pd

from database.cache import SQLiteCache
from services.commit_analyzer import build_commit_dataframe, summarize_commits
from services.github_api import GitHubClient, PaginatedResult
from services.health_analyzer import assess_repository_health, compute_portfolio_adoption
from services.issue_analyzer import build_issue_dataframe, summarize_issues
from services.language_analyzer import analyze_languages
from services.pr_analyzer import build_pr_dataframe, summarize_prs
from utils.validators import parse_iso_datetime


def _format_repo_row(
    repo: dict[str, Any],
    detail: dict[str, Any],
    health: dict[str, Any],
) -> dict[str, Any]:
    commits_res = detail.get("commits")
    pulls_res = detail.get("pulls")
    issues_res = detail.get("issues")
    contribs_res = detail.get("contributors")

    commit_items = commits_res.items if isinstance(commits_res, PaginatedResult) else []
    pull_items = pulls_res.items if isinstance(pulls_res, PaginatedResult) else []
    issue_items = issues_res.items if isinstance(issues_res, PaginatedResult) else []
    contrib_items = contribs_res.items if isinstance(contribs_res, PaginatedResult) else []

    open_prs = sum(1 for p in pull_items if p.get("state") == "open")
    merged_prs = sum(1 for p in pull_items if p.get("merged_at") is not None)
    closed_prs = sum(1 for p in pull_items if p.get("state") == "closed" and p.get("merged_at") is None)

    open_issues = sum(1 for i in issue_items if i.get("state") == "open")
    closed_issues = sum(1 for i in issue_items if i.get("state") == "closed")

    license_obj = repo.get("license") or {}
    license_name = license_obj.get("spdx_id") or license_obj.get("name") or "None"
    if license_name == "NOASSERTION":
        license_name = "Custom"

    updated_dt = parse_iso_datetime(repo.get("pushed_at") or repo.get("updated_at"))
    return {
        "repo": repo["name"],
        "full_name": repo.get("full_name", repo["name"]),
        "description": repo.get("description") or "",
        "private": bool(repo.get("private", False)),
        "fork": bool(repo.get("fork", False)),
        "archived": bool(repo.get("archived", False)),
        "topics": ", ".join(repo.get("topics") or []),
        "primary_language": repo.get("language") or "Unknown",
        "stars": int(repo.get("stargazers_count", 0)),
        "forks": int(repo.get("forks_count", 0)),
        "watchers": int(repo.get("subscribers_count", repo.get("watchers_count", 0))),
        "size_kb": int(repo.get("size", 0)),
        "default_branch": repo.get("default_branch", "main"),
        "license": license_name,
        "updated_at": updated_dt.strftime("%Y-%m-%d") if updated_dt else "N/A",
        "commits": len(commit_items) if (isinstance(commits_res, PaginatedResult) and commits_res.available) else None,
        "commits_truncated": bool(isinstance(commits_res, PaginatedResult) and commits_res.truncated),
        "pull_requests": len(pull_items) if (isinstance(pulls_res, PaginatedResult) and pulls_res.available) else None,
        "open_prs": open_prs,
        "closed_prs": closed_prs,
        "merged_prs": merged_prs,
        "issues_total": len(issue_items) if (isinstance(issues_res, PaginatedResult) and issues_res.available) else None,
        "open_issues": open_issues,
        "closed_issues": closed_issues,
        "contributors": len(contrib_items) if (isinstance(contribs_res, PaginatedResult) and contribs_res.available) else None,
        "health_score": health["total_score"],
        "health_grade": health["grade"],
        "html_url": repo.get("html_url", ""),
    }


def get_auth_and_rate_status(token: str | None = None) -> dict[str, Any]:
    """Verify token via /user (if present) and return core/search/graphql rate limits."""
    cache = SQLiteCache()
    client = GitHubClient(token=token, cache=cache)
    auth_info = client.verify_authentication(use_cache=False) if client.is_authenticated else {
        "authenticated": False,
        "login": None,
        "name": None,
    }
    rl = client.get_rate_limit(use_cache=False).to_dict()
    return {
        "authenticated": auth_info.get("authenticated", False),
        "login": auth_info.get("login"),
        "name": auth_info.get("name"),
        "rate_limit": rl,
    }


def run_full_analysis(
    username: str,
    token: str | None = None,
    include_forks: bool = True,
    max_repos: int = 15,
    max_pages_per_repo: int = 2,
    start_date: date | None = None,
    end_date: date | None = None,
    include_deep_details: bool = True,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch and analyze a GitHub account, repositories, commits, PRs, languages, and health."""
    cache = SQLiteCache()
    client = GitHubClient(token=token, cache=cache)
    auth_info = client.verify_authentication(use_cache=True) if client.is_authenticated else {
        "authenticated": False,
        "login": None,
    }

    profile = client.get_user_profile(username, use_cache=use_cache)
    repos_res = client.get_user_repos(username, include_forks=include_forks, max_pages=5, use_cache=use_cache)
    all_repos = repos_res.items
    # Analyze top N recently updated/starred repos to stay responsive and rate-limit safe
    repos_to_analyze = sorted(
        all_repos,
        key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at") or ""),
        reverse=True,
    )[:max_repos]

    since_iso = (
        datetime.combine(start_date, dt_time.min, tzinfo=timezone.utc).isoformat()
        if start_date
        else None
    )
    until_iso = (
        datetime.combine(end_date, dt_time.max, tzinfo=timezone.utc).isoformat()
        if end_date
        else None
    )

    repo_details = client.analyze_repositories_concurrently(
        owner=profile["login"],
        repos=repos_to_analyze,
        since_iso=since_iso,
        until_iso=until_iso,
        max_pages_per_repo=max_pages_per_repo,
        include_deep_details=include_deep_details,
        use_cache=use_cache,
    )

    events_res = client.get_public_events(profile["login"], max_pages=2, use_cache=use_cache)
    orgs_res = client.get_user_orgs(profile["login"], use_cache=use_cache)
    contrib_calendar = client.fetch_contribution_calendar(profile["login"], use_cache=use_cache)

    commit_df, commit_meta = build_commit_dataframe(repo_details)
    commit_summary = summarize_commits(commit_df)

    pr_df, pr_meta = build_pr_dataframe(repo_details)
    pr_summary = summarize_prs(pr_df)

    issue_df, issue_meta = build_issue_dataframe(repo_details)
    issue_summary = summarize_issues(issue_df)

    language_analytics = analyze_languages(repos_to_analyze, repo_details)

    health_results: list[dict[str, Any]] = []
    repo_rows: list[dict[str, Any]] = []
    for repo in repos_to_analyze:
        detail = repo_details.get(repo["name"], {})
        health = assess_repository_health(repo, detail)
        health_results.append(health)
        repo_rows.append(_format_repo_row(repo, detail, health))

    repo_df = pd.DataFrame(repo_rows)
    if not repo_df.empty:
        repo_df = repo_df.sort_values(["stars", "forks"], ascending=False).reset_index(drop=True)

    avg_health = round(float(repo_df["health_score"].mean()), 1) if not repo_df.empty else None
    total_stars_all = sum(int(r.get("stargazers_count", 0)) for r in all_repos)
    total_forks_all = sum(int(r.get("forks_count", 0)) for r in all_repos)

    cache.record_analysis(
        username=profile["login"],
        repo_count=len(all_repos),
        total_stars=total_stars_all,
        total_forks=total_forks_all,
        avg_health_score=avg_health,
        metadata={"analyzed_repos": len(repos_to_analyze)},
    )

    date_range_label = (
        f"{start_date.isoformat() if start_date else 'Beginning'} to "
        f"{end_date.isoformat() if end_date else 'Present'}"
        if (start_date or end_date)
        else f"Complete accessible history (up to {max_pages_per_repo * 100} items/repo)"
    )

    rate_limit = client.get_rate_limit(use_cache=False).to_dict()

    return {
        "username": profile["login"],
        "profile": profile,
        "all_repos": all_repos,
        "analyzed_repos": repos_to_analyze,
        "repos_truncated": repos_res.truncated or len(all_repos) > len(repos_to_analyze),
        "repo_details": repo_details,
        "repo_df": repo_df,
        "commit_df": commit_df,
        "commit_meta": commit_meta,
        "commit_summary": commit_summary,
        "pr_df": pr_df,
        "pr_meta": pr_meta,
        "pr_summary": pr_summary,
        "language_analytics": language_analytics,
        "health_results": health_results,
        "portfolio_adoption": compute_portfolio_adoption(health_results),
        "issue_df": issue_df,
        "issue_meta": issue_meta,
        "issue_summary": issue_summary,
        "orgs": orgs_res.items,
        "history_delta": cache.get_user_history_delta(profile["login"]),
        "events": events_res.items,
        "contrib_calendar": contrib_calendar,
        "total_stars_all": total_stars_all,
        "total_forks_all": total_forks_all,
        "date_range_label": date_range_label,
        "rate_limit": rate_limit,
        "is_authenticated": client.is_authenticated,
        "authenticated_login": auth_info.get("login"),
        "api_stats": {
            "api_requests_made": client.api_requests_made,
            "cache_hits": client.cache_hits,
        },
    }
