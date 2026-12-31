"""Unit tests for collect_top_recommendations."""

from services.health_analyzer import collect_top_recommendations


def test_collect_top_recommendations() -> None:
    data = [
        {"suggestions": ["Add LICENSE", "Add tests"]},
        {"suggestions": ["Add LICENSE"]},
    ]
    assert collect_top_recommendations(data, limit=2) == [("Add LICENSE", 2), ("Add tests", 1)]
