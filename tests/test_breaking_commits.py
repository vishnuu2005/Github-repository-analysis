"""Unit tests for count_breaking_commits."""

import pandas as pd

from services.commit_analyzer import count_breaking_commits


def test_count_breaking_commits() -> None:
    assert count_breaking_commits(pd.DataFrame()) == 0
    df = pd.DataFrame({"message": ["feat!: drop python 3.8", "fix: typo", "BREAKING CHANGE: api"]})
    assert count_breaking_commits(df) == 2
