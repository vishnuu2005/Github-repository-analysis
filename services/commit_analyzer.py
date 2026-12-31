"""Commit analytics service for RepoPulse."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import pandas as pd

from services.github_api import PaginatedResult
from utils.validators import parse_iso_datetime

_CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(?:\([^)]+\))?!?:\s",
    re.IGNORECASE,
)


def compute_bus_factor(by_contributor: pd.DataFrame) -> dict[str, Any]:
    """Compute bus factor (contributors needed for >=50% of commits) and top share."""
    if by_contributor.empty:
        return {"bus_factor": 0, "top_contributor_share_pct": 0.0}
    total = int(by_contributor["commits"].sum())
    if total <= 0:
        return {"bus_factor": 0, "top_contributor_share_pct": 0.0}
    ordered = by_contributor.sort_values("commits", ascending=False)
    top_share = round((int(ordered.iloc[0]["commits"]) / total) * 100.0, 1)
    cum = 0
    bf = 0
    for count in ordered["commits"]:
        cum += int(count)
        bf += 1
        if cum >= total * 0.5:
            break
    return {"bus_factor": bf, "top_contributor_share_pct": top_share}


def compute_commit_streaks(dates: list[date], reference_date: date | None = None) -> dict[str, int]:
    """Compute longest and current consecutive-day commit streaks."""
    if not dates:
        return {"longest_streak_days": 0, "current_streak_days": 0}
    unique_days = sorted(set(dates))
    longest = 1
    run = 1
    for i in range(1, len(unique_days)):
        if unique_days[i] - unique_days[i - 1] == timedelta(days=1):
            run += 1
            longest = max(longest, run)
        else:
            run = 1

    today = reference_date or unique_days[-1]
    current = 0
    cursor = today
    day_set = set(unique_days)
    if cursor not in day_set and (cursor - timedelta(days=1)) in day_set:
        cursor = cursor - timedelta(days=1)
    while cursor in day_set:
        current += 1
        cursor -= timedelta(days=1)
    return {"longest_streak_days": longest, "current_streak_days": current}


def classify_commit_type(message: str | None) -> str:
    """Classify a commit message into its Conventional Commits type or 'other'."""
    if not message:
        return "other"
    m = _CONVENTIONAL_RE.match(message.strip())
    return m.group(1).lower() if m else "other"


def build_commit_dataframe(
    repo_details: dict[str, dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build a deduplicated commit DataFrame and metadata about completeness.

    Deduplicates commits by (repo_name, sha) so branch/page overlaps never double-count.
    """
    rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    truncated_repos: list[str] = []
    unavailable_repos: list[str] = []
    empty_repos: list[str] = []

    for repo_name, detail in repo_details.items():
        commits_res: PaginatedResult | dict[str, Any] = detail.get("commits")
        if isinstance(commits_res, dict):
            commits_res = PaginatedResult(**commits_res)

        if not commits_res or not commits_res.available:
            unavailable_repos.append(repo_name)
            continue
        if commits_res.empty:
            empty_repos.append(repo_name)
        if commits_res.truncated:
            truncated_repos.append(repo_name)

        for item in commits_res.items:
            sha = item.get("sha")
            if not sha or (repo_name, sha) in seen_keys:
                continue
            seen_keys.add((repo_name, sha))

            commit_info = item.get("commit", {}) or {}
            author_info = commit_info.get("author", {}) or {}
            gh_author = item.get("author") or {}
            dt = parse_iso_datetime(author_info.get("date"))
            if dt is None:
                continue

            login = gh_author.get("login") if isinstance(gh_author, dict) else None
            author_name = author_info.get("name") if isinstance(author_info, dict) else None
            contributor = (login or author_name or "Unknown").strip() or "Unknown"
            message = (commit_info.get("message") or "").splitlines()[0][:120]

            rows.append(
                {
                    "repo": repo_name,
                    "sha": sha,
                    "contributor": contributor,
                    "date_utc": dt,
                    "message": message,
                    "commit_type": classify_commit_type(message),
                }
            )

    df = pd.DataFrame(rows)
    if not df.empty:
        dt_series = pd.to_datetime(df["date_utc"], utc=True)
        df["date"] = dt_series.dt.date
        df["week"] = dt_series.dt.strftime("%Y-W%W")
        df["month"] = dt_series.dt.strftime("%Y-%m")
        df["weekday"] = dt_series.dt.day_name()
        df["weekday_num"] = dt_series.dt.weekday
        df["hour"] = dt_series.dt.hour
        df = df.sort_values("date_utc", ascending=False).reset_index(drop=True)

    metadata = {
        "total_commits": len(df),
        "truncated_repos": truncated_repos,
        "unavailable_repos": unavailable_repos,
        "empty_repos": empty_repos,
        "is_complete_history": len(truncated_repos) == 0 and len(unavailable_repos) == 0,
    }
    return df, metadata


def summarize_commits(df: pd.DataFrame) -> dict[str, Any]:
    """Compute commit trends, active days, contributor & repo breakdowns."""
    if df.empty:
        return {
            "total_commits": 0,
            "unique_contributors": 0,
            "active_days": 0,
            "most_active_day": None,
            "most_active_weekday": None,
            "avg_commits_per_active_day": 0.0,
            "daily": pd.DataFrame(columns=["date", "commits"]),
            "weekly": pd.DataFrame(columns=["week", "commits"]),
            "monthly": pd.DataFrame(columns=["month", "commits"]),
            "by_repo": pd.DataFrame(columns=["repo", "commits"]),
            "by_contributor": pd.DataFrame(columns=["contributor", "commits"]),
            "heatmap": pd.DataFrame(),
            "by_type": pd.DataFrame(columns=["commit_type", "commits"]),
            "longest_streak_days": 0,
            "current_streak_days": 0,
            "bus_factor": 0,
            "top_contributor_share_pct": 0.0,
        }

    daily = df.groupby("date", as_index=False).size().rename(columns={"size": "commits"}).sort_values("date")
    weekly = df.groupby("week", as_index=False).size().rename(columns={"size": "commits"}).sort_values("week")
    monthly = df.groupby("month", as_index=False).size().rename(columns={"size": "commits"}).sort_values("month")
    by_repo = (
        df.groupby("repo", as_index=False)
        .size()
        .rename(columns={"size": "commits"})
        .sort_values("commits", ascending=False)
    )
    by_contributor = (
        df.groupby("contributor", as_index=False)
        .size()
        .rename(columns={"size": "commits"})
        .sort_values("commits", ascending=False)
    )

    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    heatmap = (
        df.groupby(["weekday", "hour"])
        .size()
        .unstack(fill_value=0)
        .reindex(index=weekday_order, fill_value=0)
    )
    for h in range(24):
        if h not in heatmap.columns:
            heatmap[h] = 0
    heatmap = heatmap[sorted(heatmap.columns)]

    streaks = compute_commit_streaks(daily["date"].tolist())
    bf_info = compute_bus_factor(by_contributor)
    top_day_row = daily.sort_values("commits", ascending=False).iloc[0]
    weekday_counts = df["weekday"].value_counts()

    return {
        "total_commits": int(len(df)),
        "unique_contributors": int(df["contributor"].nunique()),
        "active_days": int(len(daily)),
        "most_active_day": f"{top_day_row['date']} ({int(top_day_row['commits'])} commits)",
        "most_active_weekday": str(weekday_counts.index[0]) if not weekday_counts.empty else None,
        "avg_commits_per_active_day": round(len(df) / max(len(daily), 1), 2),
        "daily": daily,
        "weekly": weekly,
        "monthly": monthly,
        "by_repo": by_repo,
        "by_contributor": by_contributor,
        "heatmap": heatmap,
        "longest_streak_days": streaks["longest_streak_days"],
        "current_streak_days": streaks["current_streak_days"],
        "bus_factor": bf_info["bus_factor"],
        "top_contributor_share_pct": bf_info["top_contributor_share_pct"],
        "by_type": (
            df.groupby("commit_type", as_index=False)
            .size()
            .rename(columns={"size": "commits"})
            .sort_values("commits", ascending=False)
            if "commit_type" in df.columns
            else pd.DataFrame(columns=["commit_type", "commits"])
        ),
    }


def compute_weekend_commit_ratio(df: pd.DataFrame) -> float | None:
    """Return the percentage of commits made on Saturday or Sunday."""
    if df.empty or "weekday_num" not in df.columns:
        return None
    weekend = int(df["weekday_num"].isin([5, 6]).sum())
    return round((weekend / len(df)) * 100.0, 1)


def compute_conventional_commit_rate(df: pd.DataFrame) -> float | None:
    """Return percentage of commits following Conventional Commits format."""
    if df.empty or "commit_type" not in df.columns:
        return None
    conventional = int((df["commit_type"] != "other").sum())
    return round((conventional / len(df)) * 100.0, 1)


def get_peak_commit_hour(df: pd.DataFrame) -> int | None:
    """Return the UTC hour (0-23) with the highest commit count."""
    if df.empty or "hour" not in df.columns:
        return None
    counts = df["hour"].dropna().value_counts()
    if counts.empty:
        return None
    return int(counts.index[0])


def compute_avg_message_length(df: pd.DataFrame) -> float | None:
    """Return the average character length of commit subject lines."""
    if df.empty or "message" not in df.columns:
        return None
    lengths = df["message"].fillna("").astype(str).str.len()
    return round(float(lengths.mean()), 1)


def count_breaking_commits(df: pd.DataFrame) -> int:
    """Count commits indicating breaking changes via `!:` or BREAKING CHANGE."""
    if df.empty or "message" not in df.columns:
        return 0
    pattern = r"(?:^[a-z]+(?:\([^)]+\))?!:|BREAKING CHANGE)"
    return int(df["message"].fillna("").astype(str).str.contains(pattern, case=False, regex=True).sum())
