"""Unit tests for format_badge_html."""

from components.metrics import format_badge_html


def test_format_badge_html_escapes_script() -> None:
    rendered = format_badge_html("<script>alert(1)</script>")
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
