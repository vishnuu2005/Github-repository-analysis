"""Programming language analytics service for RepoPulse."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd


def analyze_languages(
    repos: list[dict[str, Any]],
    repo_details: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute overall byte distribution, repository counts, and per-repo breakdown."""
    byte_totals: dict[str, int] = {}
    repo_counts: dict[str, int] = {}
    per_repo_rows: list[dict[str, Any]] = []
    unavailable_repos: list[str] = []

    for repo in repos:
        name = repo["name"]
        detail = repo_details.get(name, {})
        langs = detail.get("languages")

        if isinstance(langs, dict) and langs:
            total_bytes = sum(langs.values())
            for lang, byte_count in langs.items():
                byte_totals[lang] = byte_totals.get(lang, 0) + int(byte_count)
                repo_counts[lang] = repo_counts.get(lang, 0) + 1
                per_repo_rows.append(
                    {
                        "repo": name,
                        "language": lang,
                        "bytes": int(byte_count),
                        "share_pct": round((byte_count / total_bytes) * 100, 2) if total_bytes else 0.0,
                    }
                )
        elif langs is None:
            unavailable_repos.append(name)
            primary = repo.get("language")
            if primary:
                repo_counts[primary] = repo_counts.get(primary, 0) + 1
        else:
            # Empty dict {} means language stats are available but repo has 0 code bytes
            primary = repo.get("language")
            if primary:
                repo_counts[primary] = repo_counts.get(primary, 0) + 1

    grand_total = sum(byte_totals.values())
    all_langs = sorted(set(byte_totals.keys()) | set(repo_counts.keys()))
    summary_rows = []
    for lang in all_langs:
        b = byte_totals.get(lang, 0)
        summary_rows.append(
            {
                "language": lang,
                "bytes": b,
                "share_pct": round((b / grand_total) * 100, 2) if grand_total else 0.0,
                "repo_count": repo_counts.get(lang, 0),
            }
        )

    summary_df = pd.DataFrame(summary_rows)
    if not summary_df.empty:
        summary_df = summary_df.sort_values(["bytes", "repo_count"], ascending=False).reset_index(drop=True)
    else:
        summary_df = pd.DataFrame(columns=["language", "bytes", "share_pct", "repo_count"])

    per_repo_df = pd.DataFrame(per_repo_rows)
    if per_repo_df.empty:
        per_repo_df = pd.DataFrame(columns=["repo", "language", "bytes", "share_pct"])

    return {
        "summary": summary_df,
        "per_repo": per_repo_df,
        "total_bytes": grand_total,
        "top_language": summary_df.iloc[0]["language"] if not summary_df.empty else None,
        "language_count": len(summary_df),
        "unavailable_repos": unavailable_repos,
    }


def compute_language_diversity_index(summary_df: pd.DataFrame) -> float:
    """Compute normalized Shannon diversity index (0.0-1.0) across language bytes."""
    if summary_df.empty or "bytes" not in summary_df.columns:
        return 0.0
    positives = summary_df[summary_df["bytes"] > 0]["bytes"].astype(float)
    if len(positives) <= 1:
        return 0.0
    total = float(positives.sum())
    entropy = -sum((b / total) * math.log(b / total) for b in positives)
    max_entropy = math.log(len(positives))
    return round(entropy / max_entropy, 3) if max_entropy > 0 else 0.0


def get_primary_language_share_pct(summary_df: pd.DataFrame) -> float:
    """Return the byte share percentage of the top language."""
    if summary_df.empty or "share_pct" not in summary_df.columns:
        return 0.0
    return float(summary_df.iloc[0]["share_pct"])
