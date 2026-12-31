"""Interactive Plotly chart builders for RepoPulse."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _apply_layout(fig: go.Figure, template: str, title: str, height: int = 380) -> go.Figure:
    fig.update_layout(
        template=template,
        title=title,
        height=height,
        margin=dict(l=20, r=20, t=48, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def chart_language_treemap(lang_summary: pd.DataFrame, template: str) -> go.Figure:
    fig = px.treemap(lang_summary, path=["language"], values="bytes", color="repo_count", color_continuous_scale="Blues")
    return _apply_layout(fig, template, "Language Treemap (Bytes & Repo Count)")


def chart_language_donut(lang_summary: pd.DataFrame, template: str, top_n: int = 8) -> go.Figure:
    df = lang_summary.head(top_n)
    fig = px.pie(
        df,
        names="language",
        values="bytes",
        hole=0.52,
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    return _apply_layout(fig, template, "Language Distribution (by Bytes)")


def chart_horizontal_bar(
    df: pd.DataFrame,
    x: str,
    y: str,
    title: str,
    template: str,
    color: str | None = None,
    height: int = 380,
) -> go.Figure:
    fig = px.bar(
        df.sort_values(x, ascending=True),
        x=x,
        y=y,
        orientation="h",
        color=color,
        color_discrete_sequence=["#3B82F6"],
    )
    return _apply_layout(fig, template, title, height=height)


def chart_trend_line(
    df: pd.DataFrame,
    x: str,
    y: str | list[str],
    title: str,
    template: str,
    height: int = 360,
) -> go.Figure:
    fig = px.line(df, x=x, y=y, markers=True)
    return _apply_layout(fig, template, title, height=height)


def chart_commit_heatmap(heatmap_df: pd.DataFrame, template: str) -> go.Figure:
    fig = px.imshow(
        heatmap_df,
        labels=dict(x="Hour of Day (UTC)", y="Day of Week", color="Commits"),
        aspect="auto",
        color_continuous_scale="Blues",
    )
    return _apply_layout(fig, template, "Commit Activity Heatmap (Weekday vs Hour UTC)", height=340)


def chart_contribution_calendar(days: list[dict], template: str) -> go.Figure:
    df = pd.DataFrame(days)
    df["date"] = pd.to_datetime(df["date"])
    df["week_start"] = df["date"] - pd.to_timedelta(df["date"].dt.weekday, unit="D")
    weekday_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    df["day_name"] = df["date"].dt.weekday.map(lambda i: weekday_names[i])
    pivot = df.pivot_table(
        index="day_name", columns="week_start", values="contributionCount", aggfunc="sum", fill_value=0
    ).reindex(weekday_names)

    fig = px.imshow(
        pivot,
        labels=dict(x="Week", y="Day", color="Contributions"),
        aspect="auto",
        color_continuous_scale="Greens",
    )
    return _apply_layout(fig, template, "Annual Contribution Calendar Heatmap", height=280)


def chart_pr_status_bar(by_repo: pd.DataFrame, template: str) -> go.Figure:
    melted = by_repo.head(12).melt(
        id_vars="repo", value_vars=["merged", "open", "closed"], var_name="status", value_name="count"
    )
    fig = px.bar(
        melted,
        x="repo",
        y="count",
        color="status",
        barmode="stack",
        color_discrete_map={"merged": "#10B981", "open": "#3B82F6", "closed": "#EF4444"},
    )
    return _apply_layout(fig, template, "Pull Requests by Repository & Status")


def chart_pr_merge_histogram(pr_df: pd.DataFrame, template: str) -> go.Figure:
    merged = pr_df.dropna(subset=["time_to_merge_hours"])
    fig = px.histogram(merged, x="time_to_merge_hours", nbins=20, color_discrete_sequence=["#10B981"])
    fig.update_xaxes(title="Hours to Merge")
    fig.update_yaxes(title="Pull Requests")
    return _apply_layout(fig, template, "Pull Request Time-to-Merge Distribution", height=320)


def chart_comparison_radar(comp_df: pd.DataFrame, metrics: list[str], template: str) -> go.Figure:
    fig = go.Figure()
    for _, row in comp_df.iterrows():
        vals = []
        for m in metrics:
            col_max = max(float(comp_df[m].max()), 1.0)
            vals.append(round((float(row[m]) / col_max) * 100.0, 1))
        fig.add_trace(
            go.Scatterpolar(
                r=vals + [vals[0]],
                theta=metrics + [metrics[0]],
                fill="toself",
                name=str(row["repo"]),
            )
        )
    fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])))
    return _apply_layout(fig, template, "Normalized Multi-Metric Radar (0-100%)", height=420)


def chart_comparison_grouped(comp_df: pd.DataFrame, metrics: list[str], template: str) -> go.Figure:
    melted = comp_df.melt(id_vars="repo", value_vars=metrics, var_name="metric", value_name="value")
    fig = px.bar(melted, x="repo", y="value", color="metric", barmode="group")
    return _apply_layout(fig, template, "Repository Comparison", height=420)


def chart_issue_status_donut(issue_summary: dict[str, Any], template: str) -> go.Figure:
    """Build a donut chart showing open vs closed issue counts."""
    df = pd.DataFrame({
        "status": ["Open", "Closed"],
        "count": [int(issue_summary.get("open_issues", 0)), int(issue_summary.get("closed_issues", 0))],
    })
    fig = px.pie(
        df,
        names="status",
        values="count",
        hole=0.55,
        color="status",
        color_discrete_map={"Open": "#F59E0B", "Closed": "#10B981"},
    )
    return _apply_layout(fig, template, "Issue Resolution Breakdown", height=320)


def chart_health_grade_bar(grade_counts: dict[str, int], template: str) -> go.Figure:
    """Build a bar chart of repository counts by health grade."""
    grades = ["Excellent", "Good", "Fair", "Needs Attention"]
    df = pd.DataFrame({"grade": grades, "count": [int(grade_counts.get(g, 0)) for g in grades]})
    fig = px.bar(
        df,
        x="grade",
        y="count",
        color="grade",
        color_discrete_map={
            "Excellent": "#10B981",
            "Good": "#3B82F6",
            "Fair": "#F59E0B",
            "Needs Attention": "#EF4444",
        },
    )
    return _apply_layout(fig, template, "Repository Health Grade Distribution", height=340)
