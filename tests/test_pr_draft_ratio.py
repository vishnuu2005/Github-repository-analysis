"""Unit tests for compute_draft_pr_ratio."""

import pandas as pd

from services.pr_analyzer import compute_draft_pr_ratio


def test_compute_draft_pr_ratio() -> None:
    assert compute_draft_pr_ratio(pd.DataFrame()) is None
    df = pd.DataFrame({"draft": [True, False, False, False]})
    assert compute_draft_pr_ratio(df) == 25.0
