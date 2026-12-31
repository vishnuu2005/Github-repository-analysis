"""Unit tests for compute_issue_label_counts."""

import pandas as pd

from services.issue_analyzer import compute_issue_label_counts


def test_compute_issue_label_counts() -> None:
    df = pd.DataFrame({"labels": [["bug", "ui"], ["bug"], []]})
    res = compute_issue_label_counts(df)
    assert res.iloc[0]["label"] == "bug"
    assert res.iloc[0]["count"] == 2
