"""Unit tests for sanitize_filename."""

from utils.validators import sanitize_filename


def test_sanitize_filename_cases() -> None:
    assert sanitize_filename("user/repo:name") == "user_repo_name"
    assert sanitize_filename("  ...  ") == "report"
    assert sanitize_filename("repopulse_2026.csv") == "repopulse_2026.csv"
