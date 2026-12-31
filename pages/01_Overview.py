"""Page 1: GitHub Profile & Portfolio Overview."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from components.charts import chart_horizontal_bar, chart_language_donut
from components.metrics import get_plotly_template, kpi_card, require_analysis_data
from utils.validators import parse_iso_datetime

st.title("Overview")
bundle = require_analysis_data()
if not bundle:
    st.stop()

profile = bundle["profile"]
repo_df: pd.DataFrame = bundle["repo_df"]
lang_summary: pd.DataFrame = bundle["language_analytics"]["summary"]
events = bundle.get("events", [])
template = get_plotly_template()

created_dt = parse_iso_datetime(profile.get("created_at"))
if created_dt:
    age_days = (datetime.now(timezone.utc) - created_dt).days
    age_years = round(age_days / 365.25, 1)
    age_str = f"{age_years} yrs (since {created_dt.strftime('%Y-%m-%d')})"
else:
    age_str = "Unavailable"

# Profile Header
col_avatar, col_bio = st.columns([1, 4])
with col_avatar:
    if profile.get("avatar_url"):
        st.image(profile["avatar_url"], width=120)
with col_bio:
    display_name = profile.get("name") or profile["login"]
    st.subheader(f"{display_name} (@{profile['login']})")
    st.write(profile.get("bio") or "_No biography provided on GitHub._")
    meta_parts = [f"Account Age: **{age_str}**"]
    if profile.get("location"):
        meta_parts.append(f"Location: **{profile['location']}**")
    if profile.get("company"):
        meta_parts.append(f"Company: **{profile['company']}**")
    orgs = bundle.get("orgs") or []
    if orgs:
        org_names = ", ".join(o.get("login", "") for o in orgs[:5] if o.get("login"))
        if org_names:
            meta_parts.append(f"Orgs: **{org_names}**")
    if profile.get("html_url"):
        meta_parts.append(f"[GitHub Profile]({profile['html_url']})")
    st.markdown(" | ".join(meta_parts))

delta = bundle.get("history_delta")
if delta:
    st.caption(
        f"Snapshot delta vs previous check: Repos {delta['repo_delta']:+d} | "
        f"Stars {delta['star_delta']:+d} | Forks {delta['fork_delta']:+d}"
    )

st.divider()

# KPI Row
c1, c2, c3, c4, c5 = st.columns(5)
with c1:
    kpi_card("Public Repos", profile.get("public_repos", 0), f"{len(bundle['analyzed_repos'])} deep-analyzed")
with c2:
    kpi_card("Followers", f"{profile.get('followers', 0):,}", f"Following: {profile.get('following', 0):,}")
with c3:
    kpi_card("Total Stars", f"{bundle['total_stars_all']:,}", "Across accessible repos")
with c4:
    kpi_card("Total Forks", f"{bundle['total_forks_all']:,}", "Across accessible repos")
with c5:
    push_events = sum(1 for e in events if e.get("type") == "PushEvent")
    kpi_card("Recent Push Events", push_events, "From recent public events")

if bundle.get("repos_truncated"):
    st.caption(
        f"Note: Showing deep analytics for the top {len(bundle['analyzed_repos'])} repositories "
        f"out of {len(bundle['all_repos'])} fetched. Adjust 'Max repositories' in the sidebar to expand."
    )

# Charts Row
left, right = st.columns(2)
with left:
    if not lang_summary.empty:
        st.plotly_chart(chart_language_donut(lang_summary, template), width="stretch")
    else:
        st.info("No programming language byte statistics available for these repositories.")

with right:
    if not repo_df.empty:
        top_stars = repo_df.head(10)
        st.plotly_chart(
            chart_horizontal_bar(top_stars, x="stars", y="repo", title="Top Repositories by Stars", template=template),
            width="stretch",
        )
    else:
        st.info("No repositories found for this account.")

# Recent Push Activity & Contribution Summary
st.subheader("Recent Push & Contribution Activity")
push_rows = []
for ev in events:
    if ev.get("type") == "PushEvent":
        payload = ev.get("payload") or {}
        push_rows.append(
            {
                "Date (UTC)": (ev.get("created_at") or "")[:19].replace("T", " "),
                "Repository": (ev.get("repo") or {}).get("name", ""),
                "Commits in Push": payload.get("size", len(payload.get("commits", []))),
                "Ref": (payload.get("ref") or "").replace("refs/heads/", ""),
            }
        )
if push_rows:
    st.dataframe(pd.DataFrame(push_rows).head(15), width="stretch", hide_index=True)
else:
    st.info("No recent public PushEvents returned by the GitHub Events API (events are retained for ~90 days).")
