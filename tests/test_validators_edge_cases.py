"""Edge-case unit tests for utils.validators."""

from datetime import date, timezone

from utils.validators import (
    parse_iso_datetime,
    validate_date_range,
    validate_github_username,
    validate_repo_name,
)


def test_username_edge_cases() -> None:
    assert validate_github_username("@octocat") == (True, "octocat")
    assert validate_github_username("-bad")[0] is False
    assert validate_github_username("bad-")[0] is False
    assert validate_github_username("a" * 40)[0] is False


def test_repo_name_edge_cases() -> None:
    assert validate_repo_name("RepoPulse.v2")[0] is True
    assert validate_repo_name("..")[0] is False
    assert validate_repo_name("bad/name")[0] is False


def test_date_range_and_iso_parsing() -> None:
    assert validate_date_range(date(2026, 1, 2), date(2026, 1, 1))[0] is False
    assert validate_date_range(date(2026, 1, 1), date(2026, 1, 2)) == (True, "")
    dt = parse_iso_datetime("2026-05-01T12:30:00Z")
    assert dt is not None and dt.tzinfo == timezone.utc
    assert parse_iso_datetime("not-a-date") is None
