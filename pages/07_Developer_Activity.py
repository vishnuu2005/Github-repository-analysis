"""Page 7: Developer Activity Dashboard."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import (
    chart_commit_heatmap,
    chart_contribution_calendar,
    chart_horizontal_bar,
    chart_trend_line,
)
from components.metrics import get_plotly_template, kpi_card, require_analysis_data

st.title("Developer Activity")
bundle = require_analysis_data()
if not bundle:
    st.stop()

st.info(
    "Activity metrics below reflect observable development activity indicators (commits, PRs, public events) "
    "and should not be treated as definitive measurements of developer productivity or code quality."
)

commit_df: pd.DataFrame = bundle["commit_df"]
commit_summary = bundle["commit_summary"]
pr_summary = bundle["pr_summary"]
lang_summary: pd.DataFrame = bundle["language_analytics"]["summary"]
contrib_cal = bundle.get("contrib_calendar", {})
template = get_plotly_template()

# Consistency calculation
consistency_str = "N/A"
if not commit_df.empty:
    span_days = max((commit_df["date"].max() - commit_df["date"].min()).days + 1, 1)
    active_days = commit_summary["active_days"]
    consistency_pct = round((active_days / span_days) * 100, 1)
    consistency_str = f"{consistency_pct}% ({active_days}/{span_days} days)"

c1, c2, c3, c4 = st.columns(4)
with c1:
    kpi_card("Commits Analyzed", f"{commit_summary['total_commits']:,}")
with c2:
    kpi_card("PRs Analyzed", f"{pr_summary['total_prs']:,}")
with c3:
    kpi_card(
        "Active Days",
        commit_summary["active_days"],
        f"Longest streak: {commit_summary.get('longest_streak_days', 0)}d | Bus factor: {commit_summary.get('bus_factor', 0)}",
    )
with c4:
    kpi_card("Contribution Consistency", consistency_str)

if contrib_cal.get("available") and contrib_cal.get("days"):
    st.subheader(f"GitHub Contribution Calendar ({contrib_cal.get('total_contributions', 0):,} contributions in past year)")
    st.plotly_chart(chart_contribution_calendar(contrib_cal["days"], template), width="stretch")
else:
    if contrib_cal.get("reason"):
        st.caption(f"Contribution Calendar: {contrib_cal['reason']}")
    if not commit_df.empty:
        st.plotly_chart(chart_commit_heatmap(commit_summary["heatmap"], template), width="stretch")

col1, col2 = st.columns(2)
with col1:
    if not commit_summary["weekly"].empty:
        st.plotly_chart(
            chart_trend_line(
                commit_summary["weekly"], x="week", y="commits", title="Weekly Contribution Trend", template=template
            ),
            width="stretch",
        )
with col2:
    if not commit_summary["by_repo"].empty:
        st.plotly_chart(
            chart_horizontal_bar(
                commit_summary["by_repo"].head(10),
                x="commits",
                y="repo",
                title="Most Active Repositories (by Commits)",
                template=template,
            ),
            width="stretch",
        )

if not lang_summary.empty:
    st.plotly_chart(
        chart_horizontal_bar(
            lang_summary.head(10),
            x="bytes",
            y="language",
            title="Activity by Programming Language (Bytes)",
            template=template,
        ),
        width="stretch",
    )
