"""Unit tests for summarize_health_grades."""

from services.health_analyzer import summarize_health_grades


def test_summarize_health_grades() -> None:
    res = summarize_health_grades([{"grade": "Excellent"}, {"grade": "Good"}, {"grade": "Excellent"}])
    assert res == {"Excellent": 2, "Good": 1, "Fair": 0, "Needs Attention": 0}
