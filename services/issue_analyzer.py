"""Issue analytics service for RepoPulse (strictly excludes pull requests)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from services.github_api import PaginatedResult
from utils.validators import parse_iso_datetime


def build_issue_dataframe(
    repo_details: dict[str, dict[str, Any]],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build a deduplicated Issue DataFrame excluding pull requests."""
    rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int]] = set()
    unavailable_repos: list[str] = []

    for repo_name, detail in repo_details.items():
        issues_res: PaginatedResult | dict[str, Any] = detail.get("issues")
        if isinstance(issues_res, dict):
            issues_res = PaginatedResult(**issues_res)
        if not issues_res or not issues_res.available:
            unavailable_repos.append(repo_name)
            continue

        for item in issues_res.items:
            if "pull_request" in item:
                continue
            number = item.get("number")
            if number is None or (repo_name, number) in seen_keys:
                continue
            seen_keys.add((repo_name, number))

            created_dt = parse_iso_datetime(item.get("created_at"))
            closed_dt = parse_iso_datetime(item.get("closed_at"))
            tt_close = (
                max((closed_dt - created_dt).total_seconds() / 3600.0, 0.0)
                if created_dt and closed_dt
                else None
            )
            labels = [str(lbl.get("name", "")) for lbl in (item.get("labels") or []) if isinstance(lbl, dict)]
            rows.append(
                {
                    "repo": repo_name,
                    "number": number,
                    "state": item.get("state", "open"),
                    "created_at": created_dt,
                    "closed_at": closed_dt,
                    "time_to_close_hours": tt_close,
                    "labels": labels,
                }
            )

    df = pd.DataFrame(rows)
    return df, {"total_issues": len(df), "unavailable_repos": unavailable_repos}


def summarize_issues(df: pd.DataFrame) -> dict[str, Any]:
    """Compute issue resolution rate, open/closed totals, and average close time."""
    if df.empty:
        return {
            "total_issues": 0,
            "open_issues": 0,
            "closed_issues": 0,
            "resolution_rate_pct": None,
            "avg_time_to_close_hours": None,
        }
    total = int(len(df))
    open_cnt = int((df["state"] == "open").sum())
    closed_cnt = int((df["state"] == "closed").sum())
    res_rate = round((closed_cnt / total) * 100.0, 1) if total > 0 else None
    close_times = df["time_to_close_hours"].dropna()
    avg_close = round(float(close_times.mean()), 2) if not close_times.empty else None
    return {
        "total_issues": total,
        "open_issues": open_cnt,
        "closed_issues": closed_cnt,
        "resolution_rate_pct": res_rate,
        "avg_time_to_close_hours": avg_close,
    }


def compute_issue_label_counts(df: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    """Return top issue labels sorted by descending frequency."""
    if df.empty or "labels" not in df.columns:
        return pd.DataFrame(columns=["label", "count"])
    counts: dict[str, int] = {}
    for label_list in df["labels"]:
        if isinstance(label_list, list):
            for lbl in label_list:
                if lbl:
                    counts[lbl] = counts.get(lbl, 0) + 1
    if not counts:
        return pd.DataFrame(columns=["label", "count"])
    out = pd.DataFrame([{"label": k, "count": v} for k, v in counts.items()])
    return out.sort_values(["count", "label"], ascending=[False, True]).head(top_n).reset_index(drop=True)


def compute_median_issue_close_hours(df: pd.DataFrame) -> float | None:
    """Return median time-to-close in hours for closed issues."""
    if df.empty or "time_to_close_hours" not in df.columns:
        return None
    vals = df["time_to_close_hours"].dropna()
    return round(float(vals.median()), 2) if not vals.empty else None


def count_stale_open_issues(
    df: pd.DataFrame,
    stale_days: int = 60,
    reference_time: datetime | None = None,
) -> int:
    """Count open issues older than stale_days."""
    if df.empty or "state" not in df.columns or "created_at" not in df.columns:
        return 0
    now = reference_time or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=stale_days)
    open_df = df[df["state"] == "open"]
    if open_df.empty:
        return 0
    created = pd.to_datetime(open_df["created_at"], utc=True, errors="coerce")
    return int((created < cutoff).sum())
