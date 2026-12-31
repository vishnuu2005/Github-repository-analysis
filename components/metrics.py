"""Theme injection, KPI cards, and reusable UI helpers for RepoPulse."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st


def apply_theme_css(theme: str = "dark") -> None:
    """Inject clean, responsive CSS for dark or light mode."""
    if theme == "light":
        bg = "#F8FAFC"
        surface = "#FFFFFF"
        surface_alt = "#F1F5F9"
        border = "#E2E8F0"
        text = "#0F172A"
        muted = "#475569"
        accent = "#2563EB"
    else:
        bg = "#0B1120"
        surface = "#111827"
        surface_alt = "#1E293B"
        border = "#1F2937"
        text = "#F8FAFC"
        muted = "#94A3B8"
        accent = "#3B82F6"

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {bg};
            color: {text};
        }}
        .rp-kpi-card {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 12px;
            padding: 16px 18px;
            margin-bottom: 10px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }}
        .rp-kpi-label {{
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {muted};
            margin-bottom: 6px;
        }}
        .rp-kpi-value {{
            font-size: 1.65rem;
            font-weight: 700;
            color: {text};
            line-height: 1.2;
        }}
        .rp-kpi-sub {{
            font-size: 0.78rem;
            color: {muted};
            margin-top: 4px;
        }}
        .rp-badge {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            background: {surface_alt};
            color: {accent};
            border: 1px solid {border};
        }}
        .rp-header-box {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 14px;
            padding: 20px;
            margin-bottom: 16px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_kpi_html(label: str, value: Any, subtitle: str = "") -> str:
    """Build sanitized HTML for a styled KPI card."""
    safe_label = html.escape(str(label))
    safe_value = html.escape(str(value))
    sub_html = f'<div class="rp-kpi-sub">{html.escape(str(subtitle))}</div>' if subtitle else ""
    return (
        f'<div class="rp-kpi-card">'
        f'<div class="rp-kpi-label">{safe_label}</div>'
        f'<div class="rp-kpi-value">{safe_value}</div>'
        f"{sub_html}"
        f"</div>"
    )


def kpi_card(label: str, value: Any, subtitle: str = "") -> None:
    """Render a styled KPI card."""
    st.markdown(format_kpi_html(label, value, subtitle), unsafe_allow_html=True)


def require_analysis_data() -> dict[str, Any] | None:
    """Return active analysis bundle from session_state or show a helpful empty state."""
    bundle = st.session_state.get("analysis_bundle")
    if not bundle:
        st.info(
            "Enter a GitHub username in the sidebar (for example, `vishnuu2005`) and click "
            "**Analyze Account** to load live repository, commit, pull request, language, and health analytics."
        )
        return None
    return bundle


def get_plotly_template() -> str:
    """Return the active Plotly template based on current theme."""
    return "plotly_white" if st.session_state.get("theme", "dark") == "light" else "plotly_dark"


def format_badge_html(text: str) -> str:
    """Build sanitized HTML for an inline RepoPulse pill badge."""
    return f'<span class="rp-badge">{html.escape(str(text))}</span>'
