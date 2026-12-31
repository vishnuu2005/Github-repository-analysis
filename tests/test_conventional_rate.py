"""Unit tests for compute_conventional_commit_rate."""

import pandas as pd

from services.commit_analyzer import compute_conventional_commit_rate


def test_conventional_commit_rate() -> None:
    assert compute_conventional_commit_rate(pd.DataFrame()) is None
    df = pd.DataFrame({"commit_type": ["feat", "fix", "other", "docs"]})
    assert compute_conventional_commit_rate(df) == 75.0
