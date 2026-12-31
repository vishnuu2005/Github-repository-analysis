"""Unit tests for compute_median_issue_close_hours."""

import pandas as pd

from services.issue_analyzer import compute_median_issue_close_hours


def test_median_issue_close_hours() -> None:
    assert compute_median_issue_close_hours(pd.DataFrame()) is None
    df = pd.DataFrame({"time_to_close_hours": [2.0, 10.0, 100.0, None]})
    assert compute_median_issue_close_hours(df) == 10.0
