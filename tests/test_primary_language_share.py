"""Unit tests for get_primary_language_share_pct."""

import pandas as pd

from services.language_analyzer import get_primary_language_share_pct


def test_primary_language_share() -> None:
    assert get_primary_language_share_pct(pd.DataFrame()) == 0.0
    df = pd.DataFrame({"language": ["Python", "SQL"], "share_pct": [82.5, 17.5]})
    assert get_primary_language_share_pct(df) == 82.5
