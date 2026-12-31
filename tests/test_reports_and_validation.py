"""Tests for input validation, secret redaction, and report generation."""

from __future__ import annotations

import json

import pandas as pd

from services.report_generator import (
    generate_csv_report,
    generate_excel_report,
    generate_json_report,
    generate_markdown_report,
    generate_pdf_report,
)
from utils.logger import redact_secrets
from utils.validators import validate_date_range, validate_github_username


def test_validate_github_username():
    assert validate_github_username("vishnuu2005") == (True, "vishnuu2005")
    assert validate_github_username("@octocat") == (True, "octocat")
    assert validate_github_username("")[0] is False
    assert validate_github_username("-invalid")[0] is False
    assert validate_github_username("invalid-")[0] is False
    assert validate_github_username("bad--name")[0] is False
    assert validate_github_username("a" * 40)[0] is False


def test_parse_iso_datetime_normalizes_naive_to_utc():
    from datetime import timezone as _tz

    from utils.validators import parse_iso_datetime

    dt_naive = parse_iso_datetime("2026-03-01T12:00:00")
    assert dt_naive is not None
    assert dt_naive.tzinfo == _tz.utc
    assert parse_iso_datetime("not-a-date") is None


def test_format_size_kb():
    from utils.validators import format_size_kb

    assert format_size_kb(512) == "512 KB"
    assert format_size_kb(2048) == "2.0 MB"
    assert format_size_kb(2 * 1024 * 1024) == "2.00 GB"
    assert format_size_kb(None) == "N/A"


def test_validate_date_range():
    from datetime import date

    assert validate_date_range(date(2026, 1, 1), date(2026, 1, 10))[0] is True
    assert validate_date_range(date(2026, 2, 1), date(2026, 1, 10))[0] is False


def test_secret_redaction():
    leaked = "Authorization: Bearer ghp_1234567890abcdef1234567890abcdef"
    redacted = redact_secrets(leaked)
    assert "ghp_1234567890abcdef" not in redacted
    assert "REDACTED" in redacted


def test_pdf_safe_text_normalizes_unicode_punctuation():
    from services.report_generator import _safe_text

    assert _safe_text("RepoPulse — Analytics → Ready") == "RepoPulse - Analytics -> Ready"


def test_report_generation_all_formats():
    repo_df = pd.DataFrame(
        [
            {
                "repo": "demo-repo",
                "primary_language": "Python",
                "stars": 15,
                "forks": 3,
                "commits": 42,
                "health_score": 85,
            }
        ]
    )
    bundle = {
        "profile": {"login": "vishnuu2005", "name": "Vishnu", "public_repos": 10, "followers": 5, "following": 2},
        "repo_df": repo_df,
        "language_analytics": {
            "summary": pd.DataFrame([{"language": "Python", "bytes": 12000, "share_pct": 100.0, "repo_count": 1}])
        },
        "health_results": [
            {"repo": "demo-repo", "total_score": 85, "grade": "Excellent", "license_name": "MIT", "suggestions": []}
        ],
        "commit_summary": {"total_commits": 42},
        "pr_summary": {"total_prs": 4, "merge_rate_pct": 75.0},
        "date_range_label": "Complete accessible history",
    }

    csv_bytes = generate_csv_report(repo_df)
    assert b"demo-repo" in csv_bytes

    json_bytes = generate_json_report(bundle)
    parsed = json.loads(json_bytes.decode("utf-8"))
    assert parsed["profile"]["login"] == "vishnuu2005"
    assert parsed["summary_metrics"]["total_stars"] == 15

    xlsx_bytes = generate_excel_report(bundle)
    assert xlsx_bytes[:2] == b"PK"  # ZIP/XLSX signature

    pdf_bytes = generate_pdf_report(bundle)
    assert pdf_bytes.startswith(b"%PDF")

    md_bytes = generate_markdown_report(bundle)
    assert b"# RepoPulse Analytics Report - @vishnuu2005" in md_bytes


def test_report_generators_handle_empty_bundle():
    empty_bundle = {
        "profile": {"login": "emptyuser"},
        "repo_df": pd.DataFrame(),
        "language_analytics": {"summary": pd.DataFrame()},
        "health_results": [],
        "commit_summary": {"total_commits": 0},
        "pr_summary": {"total_prs": 0, "merge_rate_pct": None},
        "date_range_label": "Complete accessible history",
    }
    assert b"repo,description" in generate_csv_report(empty_bundle["repo_df"])
    assert json.loads(generate_json_report(empty_bundle).decode("utf-8"))["summary_metrics"]["analyzed_repos"] == 0
    assert generate_excel_report(empty_bundle)[:2] == b"PK"
    assert generate_pdf_report(empty_bundle).startswith(b"%PDF")
    assert b"@emptyuser" in generate_markdown_report(empty_bundle)
