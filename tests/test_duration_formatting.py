"""Unit tests for format_duration_hours."""

from utils.validators import format_duration_hours


def test_format_duration_hours_cases() -> None:
    assert format_duration_hours(None) == "N/A"
    assert format_duration_hours(-1) == "N/A"
    assert format_duration_hours(0.5) == "30m"
    assert format_duration_hours(5.25) == "5.2h"
    assert format_duration_hours(24) == "1d"
    assert format_duration_hours(30) == "1d 6h"
