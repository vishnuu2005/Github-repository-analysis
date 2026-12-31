"""Unit tests for get_peak_commit_hour."""

import pandas as pd

from services.commit_analyzer import get_peak_commit_hour


def test_get_peak_commit_hour() -> None:
    assert get_peak_commit_hour(pd.DataFrame()) is None
    df = pd.DataFrame({"hour": [14, 14, 9, 21]})
    assert get_peak_commit_hour(df) == 14
