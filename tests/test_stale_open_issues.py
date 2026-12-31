"""Unit tests for count_stale_open_issues."""

from datetime import datetime, timezone

import pandas as pd

from services.issue_analyzer import count_stale_open_issues


def test_count_stale_open_issues() -> None:
    ref = datetime(2026, 6, 1, tzinfo=timezone.utc)
    df = pd.DataFrame({
        "state": ["open", "open", "closed"],
        "created_at": [
            datetime(2026, 2, 1, tzinfo=timezone.utc),
            datetime(2026, 5, 20, tzinfo=timezone.utc),
            datetime(2026, 1, 1, tzinfo=timezone.utc),
        ],
    })
    assert count_stale_open_issues(df, stale_days=60, reference_time=ref) == 1
