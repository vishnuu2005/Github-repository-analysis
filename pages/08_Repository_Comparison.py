"""Page 8: Repository Comparison (up to 5 repositories)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import chart_comparison_grouped, chart_comparison_radar
from components.metrics import get_plotly_template, require_analysis_data

st.title("Repository Comparison")
bundle = require_analysis_data()
if not bundle:
    st.stop()

repo_df: pd.DataFrame = bundle["repo_df"]
per_repo_langs: pd.DataFrame = bundle["language_analytics"]["per_repo"]
template = get_plotly_template()

if repo_df.empty:
    st.info("No repositories available to compare.")
    st.stop()

all_names = repo_df["repo"].tolist()
default_selection = all_names[: min(3, len(all_names))]

selected = st.multiselect(
    "Select up to 5 repositories to compare",
    options=all_names,
    default=default_selection,
    max_selections=5,
)

if not selected:
    st.info("Select at least one repository above to compare metrics.")
    st.stop()

comp_df = repo_df[repo_df["repo"].isin(selected)].copy()
comp_cols = [
    "repo",
    "primary_language",
    "stars",
    "forks",
    "commits",
    "issues_total",
    "pull_requests",
    "contributors",
    "health_score",
]
st.dataframe(comp_df[comp_cols], width="stretch", hide_index=True)

chart_df = comp_df.fillna(0)
metrics = st.multiselect(
    "Metrics to visualize",
    options=["stars", "forks", "commits", "issues_total", "pull_requests", "contributors", "health_score"],
    default=["stars", "forks", "commits", "pull_requests", "health_score"],
)
if metrics:
    st.plotly_chart(chart_comparison_grouped(chart_df, metrics, template), width="stretch")
    if len(metrics) >= 3:
        st.plotly_chart(chart_comparison_radar(chart_df, metrics, template), width="stretch")

if not per_repo_langs.empty:
    lang_sub = per_repo_langs[per_repo_langs["repo"].isin(selected)]
    if not lang_sub.empty:
        st.subheader("Language Breakdown for Selected Repositories")
        st.dataframe(lang_sub, width="stretch", hide_index=True)
