"""Page 5: Programming Language Analytics."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from components.charts import chart_horizontal_bar, chart_language_donut, chart_language_treemap
from components.metrics import get_plotly_template, kpi_card, require_analysis_data

st.title("Language Analytics")
bundle = require_analysis_data()
if not bundle:
    st.stop()

lang_data = bundle["language_analytics"]
summary_df: pd.DataFrame = lang_data["summary"]
per_repo_df: pd.DataFrame = lang_data["per_repo"]
template = get_plotly_template()

if summary_df.empty:
    st.info("No programming language statistics available for the analyzed repositories.")
    st.stop()

c1, c2, c3 = st.columns(3)
with c1:
    kpi_card("Top Language", lang_data["top_language"] or "N/A")
with c2:
    kpi_card("Languages Detected", lang_data["language_count"])
with c3:
    kpi_card("Total Code Bytes", f"{lang_data['total_bytes']:,}")

col1, col2 = st.columns(2)
view_mode = st.radio("Distribution View", ["Donut Chart", "Treemap"], horizontal=True)
with col1:
    if view_mode == "Treemap":
        st.plotly_chart(chart_language_treemap(summary_df, template), width="stretch")
    else:
        st.plotly_chart(chart_language_donut(summary_df, template), width="stretch")
with col2:
    st.plotly_chart(
        chart_horizontal_bar(
            summary_df.head(12),
            x="repo_count",
            y="language",
            title="Repository Count by Language",
            template=template,
        ),
        width="stretch",
    )

if not per_repo_df.empty:
    top_langs = summary_df.head(8)["language"].tolist()
    filtered_repo_langs = per_repo_df[per_repo_df["language"].isin(top_langs)]
    fig = px.bar(
        filtered_repo_langs,
        x="repo",
        y="share_pct",
        color="language",
        title="Language Composition by Repository (%)",
        barmode="stack",
    )
    fig.update_layout(template=template, height=400, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, width="stretch")

st.subheader("Language Breakdown Table")
st.dataframe(summary_df, width="stretch", hide_index=True)
