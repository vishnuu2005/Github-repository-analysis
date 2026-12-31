"""Unit tests for classify_pr_turnaround."""

from services.pr_analyzer import classify_pr_turnaround


def test_classify_pr_turnaround() -> None:
    assert classify_pr_turnaround(None) == "unknown"
    assert classify_pr_turnaround(2.5) == "fast"
    assert classify_pr_turnaround(12.0) == "moderate"
    assert classify_pr_turnaround(48.0) == "slow"
    assert classify_pr_turnaround(96.0) == "stale"
