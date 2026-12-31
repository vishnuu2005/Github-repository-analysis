"""Unit tests for compute_avg_message_length."""

import pandas as pd

from services.commit_analyzer import compute_avg_message_length


def test_avg_message_length() -> None:
    assert compute_avg_message_length(pd.DataFrame()) is None
    df = pd.DataFrame({"message": ["fix", "feat: add tests"]})
    assert compute_avg_message_length(df) == 9.0
