"""Page 3: Commit Analytics."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import chart_commit_heatmap, chart_horizontal_bar, chart_trend_line
from components.metrics import get_plotly_template, kpi_card, require_analysis_data
from services.commit_analyzer import summarize_commits

st.title("Commit Analytics")
bundle = require_analysis_data()
if not bundle:
    st.stop()

commit_df: pd.DataFrame = bundle["commit_df"].copy()
commit_meta = bundle["commit_meta"]
template = get_plotly_template()

# Scope disclosure
if commit_meta["is_complete_history"]:
    st.success(f"Commit Scope: **{bundle['date_range_label']}** (complete for analyzed repositories).")
else:
    st.warning(
        f"Commit Scope: **{bundle['date_range_label']}**. "
        f"Some repositories reached pagination depth ({len(commit_meta['truncated_repos'])}) "
        f"or were unavailable ({len(commit_meta['unavailable_repos'])})."
    )

if commit_df.empty:
    st.info("No commits found in the selected scope or repositories.")
    st.stop()

# Interactive repository filter
repos_available = ["All Repositories"] + sorted(commit_df["repo"].unique().tolist())
selected_repo = st.selectbox("Filter by Repository", repos_available)
if selected_repo != "All Repositories":
    commit_df = commit_df[commit_df["repo"] == selected_repo]

summary = summarize_commits(commit_df)

c1, c2, c3, c4 = st.columns(4)
with c1:
    kpi_card("Total Commits", f"{summary['total_commits']:,}")
with c2:
    kpi_card("Contributors", summary["unique_contributors"])
with c3:
    kpi_card("Active Days", summary["active_days"], f"Avg {summary['avg_commits_per_active_day']}/day")
with c4:
    kpi_card("Longest / Current Streak", f"{summary.get('longest_streak_days', 0)}d / {summary.get('current_streak_days', 0)}d", summary["most_active_weekday"] or "")

granularity = st.radio("Trend Granularity", ["Daily", "Weekly", "Monthly"], horizontal=True)
if granularity == "Daily":
    st.plotly_chart(
        chart_trend_line(summary["daily"], x="date", y="commits", title="Daily Commit Trend", template=template),
        width="stretch",
    )
elif granularity == "Weekly":
    st.plotly_chart(
        chart_trend_line(summary["weekly"], x="week", y="commits", title="Weekly Commit Trend", template=template),
        width="stretch",
    )
else:
    st.plotly_chart(
        chart_trend_line(summary["monthly"], x="month", y="commits", title="Monthly Commit Trend", template=template),
        width="stretch",
    )

st.plotly_chart(chart_commit_heatmap(summary["heatmap"], template), width="stretch")

col1, col2 = st.columns(2)
with col1:
    st.plotly_chart(
        chart_horizontal_bar(
            summary["by_repo"].head(12), x="commits", y="repo", title="Commits by Repository", template=template
        ),
        width="stretch",
    )
with col2:
    st.plotly_chart(
        chart_horizontal_bar(
            summary["by_contributor"].head(12),
            x="commits",
            y="contributor",
            title="Commits by Contributor",
            template=template,
        ),
        width="stretch",
    )

by_type = summary.get("by_type")
if by_type is not None and not by_type.empty:
    st.plotly_chart(
        chart_horizontal_bar(
            by_type,
            x="commits",
            y="commit_type",
            title="Commits by Conventional Commit Type",
            template=template,
            height=300,
        ),
        width="stretch",
    )
