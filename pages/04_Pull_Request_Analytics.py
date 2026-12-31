"""Page 4: Pull Request Analytics."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import chart_pr_merge_histogram, chart_pr_status_bar, chart_trend_line
from components.metrics import get_plotly_template, kpi_card, require_analysis_data
from services.pr_analyzer import summarize_prs

st.title("Pull Request Analytics")
bundle = require_analysis_data()
if not bundle:
    st.stop()

pr_df: pd.DataFrame = bundle["pr_df"].copy()
pr_meta = bundle["pr_meta"]
template = get_plotly_template()

st.caption("Pull request metrics are retrieved exclusively from GitHub's `/pulls` endpoint (never mixed with issues).")
if not pr_meta["is_complete"]:
    st.warning(
        f"Note: {len(pr_meta['truncated_repos'])} repo(s) hit pagination depth and "
        f"{len(pr_meta['unavailable_repos'])} repo(s) were unavailable."
    )

if pr_df.empty:
    st.info("No pull requests found across the analyzed repositories.")
    st.stop()

repos = ["All Repositories"] + sorted(pr_df["repo"].unique().tolist())
selected_repo = st.selectbox("Filter by Repository", repos)
if selected_repo != "All Repositories":
    pr_df = pr_df[pr_df["repo"] == selected_repo]

summary = summarize_prs(pr_df)

c1, c2, c3, c4, c5 = st.columns(5)
with c1:
    kpi_card("Total PRs", summary["total_prs"])
with c2:
    kpi_card("Merged PRs", summary["merged_prs"])
with c3:
    kpi_card("Open / Closed", f"{summary['open_prs']} / {summary['closed_prs']}")
with c4:
    mr = f"{summary['merge_rate_pct']}%" if summary["merge_rate_pct"] is not None else "N/A"
    kpi_card("Merge Rate", mr, "Merged / resolved PRs")
with c5:
    ttm = f"{summary['avg_time_to_merge_hours']} hrs" if summary["avg_time_to_merge_hours"] is not None else "N/A"
    med = summary.get("median_time_to_merge_hours")
    sub = f"Median: {med} hrs | Drafts: {summary.get('draft_prs', 0)}" if med is not None else f"Drafts: {summary.get('draft_prs', 0)}"
    kpi_card("Avg Time to Merge", ttm, sub)

col1, col2 = st.columns(2)
with col1:
    if not summary["monthly_trends"].empty:
        st.plotly_chart(
            chart_trend_line(
                summary["monthly_trends"],
                x="month",
                y=["merged", "open", "closed"],
                title="Pull Request Trends Over Time",
                template=template,
            ),
            width="stretch",
        )
with col2:
    if not summary["by_repo"].empty:
        st.plotly_chart(chart_pr_status_bar(summary["by_repo"], template), width="stretch")

if not pr_df["time_to_merge_hours"].dropna().empty:
    st.plotly_chart(chart_pr_merge_histogram(pr_df, template), width="stretch")

st.subheader("Contributor-wise Pull Request Statistics")
st.dataframe(summary["by_contributor"], width="stretch", hide_index=True)
