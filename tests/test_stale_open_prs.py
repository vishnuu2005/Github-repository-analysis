"""Unit tests for count_stale_open_prs."""

from datetime import datetime, timezone

import pandas as pd

from services.pr_analyzer import count_stale_open_prs


def test_count_stale_open_prs() -> None:
    ref = datetime(2026, 6, 1, tzinfo=timezone.utc)
    df = pd.DataFrame({
        "status": ["open", "open", "merged"],
        "created_at": [
            datetime(2026, 4, 1, tzinfo=timezone.utc),
            datetime(2026, 5, 25, tzinfo=timezone.utc),
            datetime(2026, 1, 1, tzinfo=timezone.utc),
        ],
    })
    assert count_stale_open_prs(df, stale_days=30, reference_time=ref) == 1
