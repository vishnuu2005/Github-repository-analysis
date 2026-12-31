"""Unit tests for Plotly chart builders and UI helpers."""

from __future__ import annotations

import pandas as pd

from components.charts import (
    chart_comparison_radar,
    chart_language_treemap,
    chart_pr_merge_histogram,
)


def test_new_chart_builders_return_plotly_figures():
    lang_df = pd.DataFrame([{"language": "Python", "bytes": 5000, "repo_count": 2}])
    fig_tree = chart_language_treemap(lang_df, "plotly_dark")
    assert len(fig_tree.data) == 1

    pr_df = pd.DataFrame([{"time_to_merge_hours": 4.5}, {"time_to_merge_hours": 10.0}])
    fig_hist = chart_pr_merge_histogram(pr_df, "plotly_dark")
    assert len(fig_hist.data) == 1

    comp_df = pd.DataFrame(
        [
            {"repo": "a", "stars": 10, "forks": 2, "health_score": 80},
            {"repo": "b", "stars": 20, "forks": 5, "health_score": 90},
        ]
    )
    fig_radar = chart_comparison_radar(comp_df, ["stars", "forks", "health_score"], "plotly_dark")
    assert len(fig_radar.data) == 2
