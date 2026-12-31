"""Unit tests for health_score_to_badge_label."""

from services.health_analyzer import health_score_to_badge_label


def test_health_score_to_badge_label() -> None:
    assert health_score_to_badge_label(85) == "Healthy"
    assert health_score_to_badge_label(60) == "Needs Attention"
    assert health_score_to_badge_label(30) == "At Risk"
