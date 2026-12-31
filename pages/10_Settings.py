"""Page 10: Theme, Token Configuration, SQLite Cache, and Analysis History."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from database.cache import SQLiteCache
from utils.config import get_config

st.title("Settings")

# Appearance
st.subheader("Appearance")
current_theme = st.session_state.get("theme", "dark")
selected_theme = st.radio(
    "Dashboard Theme",
    options=["dark", "light"],
    index=0 if current_theme == "dark" else 1,
    horizontal=True,
)
if selected_theme != current_theme:
    st.session_state["theme"] = selected_theme
    st.rerun()

st.divider()

# GitHub Token Management
st.subheader("GitHub API Authentication")
env_token_present = bool(get_config().get_env_token())
st.write(
    f"`.env` `GITHUB_TOKEN` detected: **{'Yes' if env_token_present else 'No'}** "
    "(Configure `GITHUB_TOKEN` in a local `.env` file for persistent authentication.)"
)
session_tok = st.text_input(
    "Optional Session Token (stored in memory only, never saved to disk or logs)",
    type="password",
    value="",
    placeholder="ghp_... or github_pat_...",
)
c1, c2 = st.columns([1, 1])
if c1.button("Apply Session Token"):
    if session_tok.strip():
        st.session_state["session_token"] = session_tok.strip()
        st.session_state.pop("auth_status_fp", None)
        st.session_state.pop("analysis_bundle", None)
        st.success("Session token applied in memory.")
        st.rerun()
    else:
        st.warning("Enter a token before applying.")
if c2.button("Clear Session Token"):
    st.session_state.pop("session_token", None)
    st.session_state.pop("auth_status_fp", None)
    st.session_state.pop("analysis_bundle", None)
    st.session_state.pop("auth_status", None)
    st.info("Session token cleared.")
    st.rerun()

st.divider()

# SQLite Cache & Analysis History
st.subheader("SQLite Cache & Analysis History")
cache = SQLiteCache()
stats = cache.get_stats()
m1, m2, m3, m4 = st.columns(4)
m1.metric("Active Cache Entries", stats["active_entries"])
m2.metric("Total Cache Rows", stats["total_entries"])
m3.metric("History Records", stats["history_entries"])
m4.metric("Database Size (KB)", stats["db_size_kb"])

b1, b2 = st.columns(2)
if b1.button("Purge Expired Cache"):
    removed = cache.purge_expired()
    st.success(f"Removed {removed} expired cache entries.")
if b2.button("Clear All Cache"):
    removed = cache.clear_all()
    st.success(f"Cleared {removed} cache entries.")

history = cache.get_recent_history(limit=15)
if history:
    hist_df = pd.DataFrame(
        [
            {
                "Username": h["username"],
                "Analyzed At (UTC)": datetime.fromtimestamp(h["analyzed_at"], tz=timezone.utc).strftime(
                    "%Y-%m-%d %H:%M"
                ),
                "Repos": h["repo_count"],
                "Total Stars": h["total_stars"],
                "Total Forks": h["total_forks"],
                "Avg Health": h["avg_health_score"],
            }
            for h in history
        ]
    )
    st.dataframe(hist_df, width="stretch", hide_index=True)
else:
    st.info("No analysis history recorded yet.")
