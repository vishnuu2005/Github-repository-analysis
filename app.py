"""RepoPulse — GitHub Repository Analytics Dashboard entrypoint."""

from __future__ import annotations

import streamlit as st

from components.metrics import apply_theme_css
from components.sidebar import render_sidebar

st.set_page_config(
    page_title="RepoPulse | GitHub Analytics",
    page_icon=":bar_chart:",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "theme" not in st.session_state:
    st.session_state["theme"] = "dark"

apply_theme_css(st.session_state["theme"])
render_sidebar()

pages = [
    st.Page("pages/01_Overview.py", title="Overview", default=True),
    st.Page("pages/02_Repository_Analytics.py", title="Repository Analytics"),
    st.Page("pages/03_Commit_Analytics.py", title="Commit Analytics"),
    st.Page("pages/04_Pull_Request_Analytics.py", title="Pull Request Analytics"),
    st.Page("pages/05_Language_Analytics.py", title="Language Analytics"),
    st.Page("pages/06_Repository_Health.py", title="Repository Health"),
    st.Page("pages/07_Developer_Activity.py", title="Developer Activity"),
    st.Page("pages/08_Repository_Comparison.py", title="Repository Comparison"),
    st.Page("pages/09_Reports.py", title="Reports"),
    st.Page("pages/10_Settings.py", title="Settings"),
]

nav = st.navigation(pages)
nav.run()
