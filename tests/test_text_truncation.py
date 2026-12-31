"""Unit tests for truncate_text."""

from utils.validators import truncate_text


def test_truncate_text_behavior() -> None:
    assert truncate_text(None) == ""
    assert truncate_text("short", max_length=20) == "short"
    assert truncate_text("hello world repository", max_length=14) == "hello world..."
    assert truncate_text("abcdef", max_length=2, suffix="...") == "ab"
