"""Unit tests for parse_env_bool."""

from utils.config import parse_env_bool


def test_parse_env_bool(monkeypatch) -> None:
    monkeypatch.delenv("RP_TEST_FLAG", raising=False)
    assert parse_env_bool("RP_TEST_FLAG", default=True) is True
    monkeypatch.setenv("RP_TEST_FLAG", "yes")
    assert parse_env_bool("RP_TEST_FLAG", default=False) is True
    monkeypatch.setenv("RP_TEST_FLAG", "0")
    assert parse_env_bool("RP_TEST_FLAG", default=True) is False
    monkeypatch.setenv("RP_TEST_FLAG", "invalid")
    assert parse_env_bool("RP_TEST_FLAG", default=False) is False
