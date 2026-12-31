"""Unit tests for compute_weekend_commit_ratio."""

import pandas as pd

from services.commit_analyzer import compute_weekend_commit_ratio


def test_weekend_commit_ratio() -> None:
    assert compute_weekend_commit_ratio(pd.DataFrame()) is None
    df = pd.DataFrame({"weekday_num": [0, 1, 5, 6]})
    assert compute_weekend_commit_ratio(df) == 50.0
