"""Unit tests for compute_language_diversity_index."""

import pandas as pd

from services.language_analyzer import compute_language_diversity_index


def test_language_diversity_index() -> None:
    assert compute_language_diversity_index(pd.DataFrame()) == 0.0
    single = pd.DataFrame({"bytes": [1000]})
    assert compute_language_diversity_index(single) == 0.0
    balanced = pd.DataFrame({"bytes": [500, 500]})
    assert compute_language_diversity_index(balanced) == 1.0
