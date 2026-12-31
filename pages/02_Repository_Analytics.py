"""Page 2: Repository Analytics."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import chart_horizontal_bar
from components.metrics import get_plotly_template, kpi_card, require_analysis_data
from utils.validators import format_size_kb

st.title("Repository Analytics")
bundle = require_analysis_data()
if not bundle:
    st.stop()

repo_df: pd.DataFrame = bundle["repo_df"].copy()
template = get_plotly_template()

if repo_df.empty:
    st.info("No repositories available for the current filter settings.")
    st.stop()

# Search, Filter, Sort Controls
f1, f2, f3, f4 = st.columns([2, 1.5, 1.5, 1])
search_q = f1.text_input("Search repositories", placeholder="Filter by name or description...")
languages = ["All"] + sorted(repo_df["primary_language"].dropna().unique().tolist())
selected_lang = f2.selectbox("Primary Language", languages)
sort_by = f3.selectbox(
    "Sort by",
    ["stars", "forks", "commits", "pull_requests", "health_score", "size_kb", "updated_at"],
)
sort_desc = f4.checkbox("Descending", value=True)

filtered = repo_df.copy()
if search_q.strip():
    q = search_q.strip().lower()
    filtered = filtered[
        filtered["repo"].str.lower().str.contains(q, na=False)
        | filtered["description"].str.lower().str.contains(q, na=False)
    ]
if selected_lang != "All":
    filtered = filtered[filtered["primary_language"] == selected_lang]

hide_archived = st.checkbox("Hide archived repositories", value=False)
if hide_archived and "archived" in filtered.columns:
    filtered = filtered[~filtered["archived"]]

filtered = filtered.sort_values(sort_by, ascending=not sort_desc, na_position="last")
filtered["size_readable"] = filtered["size_kb"].map(format_size_kb)

c1, c2, c3, c4 = st.columns(4)
with c1:
    kpi_card("Matching Repos", len(filtered))
with c2:
    kpi_card("Stars (Filtered)", f"{int(filtered['stars'].sum()):,}")
with c3:
    kpi_card("Forks (Filtered)", f"{int(filtered['forks'].sum()):,}")
with c4:
    avg_h = round(float(filtered["health_score"].mean()), 1) if not filtered.empty else 0
    kpi_card("Avg Health Score", f"{avg_h}/100")

display_cols = [
    "repo",
    "description",
    "primary_language",
    "stars",
    "forks",
    "watchers",
    "commits",
    "pull_requests",
    "open_prs",
    "merged_prs",
    "closed_prs",
    "open_issues",
    "closed_issues",
    "contributors",
    "size_readable",
    "size_kb",
    "default_branch",
    "license",
    "updated_at",
    "health_score",
]
st.dataframe(filtered[display_cols], width="stretch", hide_index=True)

if not filtered.empty:
    st.plotly_chart(
        chart_horizontal_bar(
            filtered.head(15),
            x=sort_by if sort_by != "updated_at" else "stars",
            y="repo",
            title=f"Top Repositories by {sort_by if sort_by != 'updated_at' else 'stars'}",
            template=template,
        ),
        width="stretch",
    )
