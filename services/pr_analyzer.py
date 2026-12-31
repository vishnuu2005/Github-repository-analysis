"""Pull Request analytics service for RepoPulse."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from services.github_api import PaginatedResult
from utils.validators import parse_iso_datetime


def build_pr_dataframe(
    repo_details: dict[str, dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build a deduplicated Pull Request DataFrame from /pulls API responses."""
    rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int]] = set()
    truncated_repos: list[str] = []
    unavailable_repos: list[str] = []

    for repo_name, detail in repo_details.items():
        pulls_res: PaginatedResult | dict[str, Any] = detail.get("pulls")
        if isinstance(pulls_res, dict):
            pulls_res = PaginatedResult(**pulls_res)

        if not pulls_res or not pulls_res.available:
            unavailable_repos.append(repo_name)
            continue
        if pulls_res.truncated:
            truncated_repos.append(repo_name)

        for pr in pulls_res.items:
            number = pr.get("number")
            if number is None or (repo_name, number) in seen_keys:
                continue
            seen_keys.add((repo_name, number))

            created_dt = parse_iso_datetime(pr.get("created_at"))
            closed_dt = parse_iso_datetime(pr.get("closed_at"))
            merged_dt = parse_iso_datetime(pr.get("merged_at"))
            is_merged = merged_dt is not None

            if is_merged:
                status = "merged"
            elif pr.get("state") == "open":
                status = "open"
            else:
                status = "closed"

            time_to_merge_hours: float | None = None
            if created_dt and merged_dt:
                time_to_merge_hours = max((merged_dt - created_dt).total_seconds() / 3600.0, 0.0)

            user_obj = pr.get("user") or {}
            author_login = (user_obj.get("login") if isinstance(user_obj, dict) else None) or "Unknown"
            rows.append(
                {
                    "repo": repo_name,
                    "number": number,
                    "title": pr.get("title") or "",
                    "author": author_login,
                    "status": status,
                    "created_at": created_dt,
                    "closed_at": closed_dt,
                    "merged_at": merged_dt,
                    "month": created_dt.strftime("%Y-%m") if created_dt else None,
                    "time_to_merge_hours": time_to_merge_hours,
                    "draft": bool(pr.get("draft", False)),
                    "html_url": pr.get("html_url", ""),
                }
            )

    df = pd.DataFrame(rows)
    if not df.empty:
        created_series = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
        df["month"] = created_series.dt.strftime("%Y-%m")
        df = df.sort_values("created_at", ascending=False).reset_index(drop=True)

    metadata = {
        "total_prs": len(df),
        "truncated_repos": truncated_repos,
        "unavailable_repos": unavailable_repos,
        "is_complete": len(truncated_repos) == 0 and len(unavailable_repos) == 0,
    }
    return df, metadata


def summarize_prs(df: pd.DataFrame) -> dict[str, Any]:
    """Compute PR counts, merge rate, average time to merge, trends, and contributor stats."""
    if df.empty:
        return {
            "total_prs": 0,
            "open_prs": 0,
            "closed_prs": 0,
            "merged_prs": 0,
            "merge_rate_pct": None,
            "avg_time_to_merge_hours": None,
            "median_time_to_merge_hours": None,
            "p90_time_to_merge_hours": None,
            "draft_prs": 0,
            "monthly_trends": pd.DataFrame(columns=["month", "open", "closed", "merged", "total"]),
            "by_repo": pd.DataFrame(columns=["repo", "open", "closed", "merged", "total"]),
            "by_contributor": pd.DataFrame(
                columns=["author", "total_prs", "merged_prs", "open_prs", "closed_prs", "merge_rate_pct"]
            ),
        }

    total_prs = int(len(df))
    open_prs = int((df["status"] == "open").sum())
    closed_prs = int((df["status"] == "closed").sum())
    merged_prs = int((df["status"] == "merged").sum())

    # Merge rate across resolved (merged + closed unmerged) PRs; None when no PRs are resolved yet
    resolved = merged_prs + closed_prs
    merge_rate_pct = round((merged_prs / resolved) * 100, 1) if resolved > 0 else None

    merged_times = df["time_to_merge_hours"].dropna()
    avg_time_to_merge_hours = round(float(merged_times.mean()), 2) if not merged_times.empty else None
    median_time_to_merge_hours = round(float(merged_times.median()), 2) if not merged_times.empty else None
    p90_time_to_merge_hours = round(float(merged_times.quantile(0.9)), 2) if not merged_times.empty else None
    draft_prs = int(df["draft"].sum()) if "draft" in df.columns else 0

    monthly = (
        df.dropna(subset=["month"])
        .groupby(["month", "status"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    for col in ("open", "closed", "merged"):
        if col not in monthly.columns:
            monthly[col] = 0
    monthly["total"] = monthly["open"] + monthly["closed"] + monthly["merged"]
    monthly = monthly.sort_values("month")

    by_repo = df.groupby(["repo", "status"]).size().unstack(fill_value=0).reset_index()
    for col in ("open", "closed", "merged"):
        if col not in by_repo.columns:
            by_repo[col] = 0
    by_repo["total"] = by_repo["open"] + by_repo["closed"] + by_repo["merged"]
    by_repo = by_repo.sort_values("total", ascending=False)

    by_contrib = df.groupby(["author", "status"]).size().unstack(fill_value=0).reset_index()
    for col in ("open", "closed", "merged"):
        if col not in by_contrib.columns:
            by_contrib[col] = 0
    by_contrib["total_prs"] = by_contrib["open"] + by_contrib["closed"] + by_contrib["merged"]
    by_contrib = by_contrib.rename(
        columns={"merged": "merged_prs", "open": "open_prs", "closed": "closed_prs"}
    )
    resolved_c = by_contrib["merged_prs"] + by_contrib["closed_prs"]
    by_contrib["merge_rate_pct"] = (
        (by_contrib["merged_prs"] / resolved_c.replace(0, pd.NA)) * 100
    ).fillna(0.0).round(1)
    by_contrib = by_contrib.sort_values("total_prs", ascending=False)

    return {
        "total_prs": total_prs,
        "open_prs": open_prs,
        "closed_prs": closed_prs,
        "merged_prs": merged_prs,
        "merge_rate_pct": merge_rate_pct,
        "avg_time_to_merge_hours": avg_time_to_merge_hours,
        "median_time_to_merge_hours": median_time_to_merge_hours,
        "p90_time_to_merge_hours": p90_time_to_merge_hours,
        "draft_prs": draft_prs,
        "monthly_trends": monthly,
        "by_repo": by_repo,
        "by_contributor": by_contrib,
    }


def classify_pr_turnaround(hours: float | None) -> str:
    """Classify PR merge turnaround time into fast/moderate/slow/stale/unknown."""
    if hours is None or hours < 0:
        return "unknown"
    if hours < 4:
        return "fast"
    if hours < 24:
        return "moderate"
    if hours < 72:
        return "slow"
    return "stale"


def compute_draft_pr_ratio(df: pd.DataFrame) -> float | None:
    """Return the percentage of pull requests marked as draft."""
    if df.empty or "draft" not in df.columns:
        return None
    drafts = int(df["draft"].astype(bool).sum())
    return round((drafts / len(df)) * 100.0, 1)


def count_stale_open_prs(
    df: pd.DataFrame,
    stale_days: int = 30,
    reference_time: datetime | None = None,
) -> int:
    """Count open pull requests older than stale_days."""
    if df.empty or "status" not in df.columns or "created_at" not in df.columns:
        return 0
    now = reference_time or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=stale_days)
    open_df = df[df["status"] == "open"]
    if open_df.empty:
        return 0
    created = pd.to_datetime(open_df["created_at"], utc=True, errors="coerce")
    return int((created < cutoff).sum())
