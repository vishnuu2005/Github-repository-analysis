"""Unit tests for chart_issue_status_donut."""

from components.charts import chart_issue_status_donut


def test_chart_issue_status_donut() -> None:
    fig = chart_issue_status_donut({"open_issues": 3, "closed_issues": 7}, "plotly_dark")
    assert len(fig.data) == 1
    assert fig.layout.title.text == "Issue Resolution Breakdown"
