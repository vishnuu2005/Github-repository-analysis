"""Input validation helpers for GitHub usernames, repositories, and dates."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

_GITHUB_USERNAME_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$")
_GITHUB_REPO_RE = re.compile(r"^[a-zA-Z0-9._-]{1,100}$")


def validate_github_username(username: str) -> tuple[bool, str]:
    """Validate a GitHub username against GitHub's naming rules.

    Returns:
        Tuple of (is_valid, normalized_username_or_error_message).
    """
    if not isinstance(username, str):
        return False, "Username must be a text string."
    cleaned = username.strip()
    if not cleaned:
        return False, "Please enter a GitHub username."
    if cleaned.startswith("@"):
        cleaned = cleaned[1:].strip()
    if len(cleaned) > 39:
        return False, "GitHub usernames cannot exceed 39 characters."
    if not _GITHUB_USERNAME_RE.match(cleaned):
        return (
            False,
            "Invalid GitHub username. Use only alphanumeric characters or single hyphens "
            "(cannot start or end with a hyphen).",
        )
    return True, cleaned


def validate_repo_name(repo_name: str) -> tuple[bool, str]:
    """Validate a GitHub repository name."""
    if not isinstance(repo_name, str):
        return False, "Repository name must be a string."
    cleaned = repo_name.strip()
    if not cleaned or cleaned in {".", ".."}:
        return False, "Invalid repository name."
    if not _GITHUB_REPO_RE.match(cleaned):
        return False, "Repository name contains unsupported characters."
    return True, cleaned


def format_size_kb(size_kb: int | float | None) -> str:
    """Format repository size in KB into a human-readable KB/MB/GB string."""
    if size_kb is None or size_kb < 0:
        return "N/A"
    val = float(size_kb)
    if val < 1024:
        return f"{int(val)} KB"
    if val < 1024 * 1024:
        return f"{val / 1024:.1f} MB"
    return f"{val / (1024 * 1024):.2f} GB"


def validate_date_range(start_date: date | None, end_date: date | None) -> tuple[bool, str]:
    """Validate that start_date is not after end_date."""
    if start_date and end_date and start_date > end_date:
        return False, "Start date cannot be after end date."
    return True, ""


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Safely parse an ISO-8601 timestamp and ensure UTC awareness."""
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def format_duration_hours(hours: float | int | None) -> str:
    """Format a duration in hours into a concise human-readable string."""
    if hours is None or hours < 0:
        return "N/A"
    val = float(hours)
    if val < 1.0:
        return f"{round(val * 60)}m"
    if val < 24.0:
        return f"{val:.1f}h"
    days = int(val // 24)
    rem_hours = round(val % 24)
    if rem_hours == 24:
        days += 1
        rem_hours = 0
    return f"{days}d {rem_hours}h" if rem_hours else f"{days}d"


def truncate_text(text: str | None, max_length: int = 80, suffix: str = "...") -> str:
    """Truncate text to max_length characters, appending suffix if shortened."""
    if not text:
        return ""
    cleaned = str(text).strip()
    if max_length <= 0:
        return ""
    if len(cleaned) <= max_length:
        return cleaned
    if len(suffix) >= max_length:
        return cleaned[:max_length]
    return cleaned[: max_length - len(suffix)].rstrip() + suffix


def sanitize_filename(name: str, replacement: str = "_") -> str:
    """Sanitize a string for safe use as a cross-platform filename."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', replacement, str(name or "").strip())
    cleaned = cleaned.strip(". ")
    return cleaned or "report"


def clamp_int(value: int, min_val: int, max_val: int) -> int:
    """Clamp an integer value to the inclusive [min_val, max_val] range."""
    if min_val > max_val:
        raise ValueError("min_val cannot exceed max_val")
    return max(min_val, min(int(value), max_val))
