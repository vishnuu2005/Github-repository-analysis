"""Unit tests for chart_health_grade_bar."""

from components.charts import chart_health_grade_bar


def test_chart_health_grade_bar() -> None:
    fig = chart_health_grade_bar({"Excellent": 2, "Good": 3, "Fair": 1, "Needs Attention": 0}, "plotly_white")
    assert len(fig.data) >= 1
    assert fig.layout.title.text == "Repository Health Grade Distribution"
