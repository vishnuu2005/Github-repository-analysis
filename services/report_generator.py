"""Exportable report generation (CSV, Excel, JSON, and PDF) for RepoPulse."""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from fpdf import FPDF

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> Any:
    """Neutralize spreadsheet formula injection in exported string cells."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _sanitize_dataframe_for_export(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    clean = df.copy()
    for col in clean.select_dtypes(include=["object", "string"]).columns:
        clean[col] = clean[col].map(sanitize_spreadsheet_cell)
    return clean


_UNICODE_ASCII_MAP = str.maketrans(
    {
        "\u2014": "-",
        "\u2013": "-",
        "\u2022": "*",
        "\u2192": "->",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
    }
)


def _safe_text(text: Any) -> str:
    """Normalize common Unicode punctuation and encode safely for Latin-1 PDF fonts."""
    s = str(text if text is not None else "").translate(_UNICODE_ASCII_MAP)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def generate_csv_report(repo_df: pd.DataFrame) -> bytes:
    """Generate a UTF-8 CSV report of repository metrics."""
    if repo_df.empty:
        return b"repo,description,stars,forks,commits,pull_requests,issues,health_score\n"
    return _sanitize_dataframe_for_export(repo_df).to_csv(index=False).encode("utf-8")


def generate_json_report(bundle: dict[str, Any]) -> bytes:
    """Generate a structured JSON analytics report."""
    profile = bundle.get("profile", {})
    repo_df: pd.DataFrame = bundle.get("repo_df", pd.DataFrame())
    lang_summary: pd.DataFrame = bundle.get("language_analytics", {}).get("summary", pd.DataFrame())
    health_list: list[dict[str, Any]] = bundle.get("health_results", [])
    pr_summary = bundle.get("pr_summary", {})
    commit_summary = bundle.get("commit_summary", {})

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "date_range": bundle.get("date_range_label", "All accessible history"),
        "profile": {
            "login": profile.get("login"),
            "name": profile.get("name"),
            "bio": profile.get("bio"),
            "public_repos": profile.get("public_repos"),
            "followers": profile.get("followers"),
            "following": profile.get("following"),
            "created_at": profile.get("created_at"),
        },
        "summary_metrics": {
            "analyzed_repos": int(len(repo_df)),
            "total_stars": int(repo_df["stars"].sum()) if not repo_df.empty else 0,
            "total_forks": int(repo_df["forks"].sum()) if not repo_df.empty else 0,
            "total_commits_fetched": commit_summary.get("total_commits", 0),
            "total_prs_fetched": pr_summary.get("total_prs", 0),
            "pr_merge_rate_pct": pr_summary.get("merge_rate_pct"),
            "avg_health_score": round(float(repo_df["health_score"].mean()), 1)
            if not repo_df.empty and "health_score" in repo_df.columns
            else None,
        },
        "repositories": repo_df.to_dict(orient="records") if not repo_df.empty else [],
        "languages": lang_summary.to_dict(orient="records") if not lang_summary.empty else [],
        "health_assessments": health_list,
    }
    return json.dumps(payload, indent=2, default=str).encode("utf-8")


def generate_excel_report(bundle: dict[str, Any]) -> bytes:
    """Generate a multi-sheet Excel (.xlsx) workbook."""
    output = io.BytesIO()
    profile = bundle.get("profile", {})
    repo_df: pd.DataFrame = bundle.get("repo_df", pd.DataFrame())
    lang_summary: pd.DataFrame = bundle.get("language_analytics", {}).get("summary", pd.DataFrame())
    health_list: list[dict[str, Any]] = bundle.get("health_results", [])

    summary_rows = [
        {"Metric": "GitHub Username", "Value": profile.get("login", "N/A")},
        {"Metric": "Display Name", "Value": profile.get("name") or "N/A"},
        {"Metric": "Date Range", "Value": bundle.get("date_range_label", "All accessible history")},
        {"Metric": "Public Repositories", "Value": profile.get("public_repos", 0)},
        {"Metric": "Followers", "Value": profile.get("followers", 0)},
        {"Metric": "Following", "Value": profile.get("following", 0)},
        {"Metric": "Analyzed Repositories", "Value": len(repo_df)},
        {"Metric": "Total Stars", "Value": int(repo_df["stars"].sum()) if not repo_df.empty else 0},
        {"Metric": "Total Forks", "Value": int(repo_df["forks"].sum()) if not repo_df.empty else 0},
        {
            "Metric": "Total Commits (Fetched)",
            "Value": bundle.get("commit_summary", {}).get("total_commits", 0),
        },
        {
            "Metric": "Total Pull Requests (Fetched)",
            "Value": bundle.get("pr_summary", {}).get("total_prs", 0),
        },
        {
            "Metric": "PR Merge Rate (%)",
            "Value": bundle.get("pr_summary", {}).get("merge_rate_pct", "N/A"),
        },
    ]
    summary_df = pd.DataFrame(summary_rows)

    health_rows = [
        {
            "Repository": h["repo"],
            "Score (0-100)": h["total_score"],
            "Grade": h["grade"],
            "License": h["license_name"],
            "Recommendations": "; ".join(h["suggestions"]) if h["suggestions"] else "None",
        }
        for h in health_list
    ]
    health_df = pd.DataFrame(health_rows)

    safe_repo_df = _sanitize_dataframe_for_export(repo_df)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        _sanitize_dataframe_for_export(summary_df).to_excel(writer, sheet_name="Overview", index=False)
        (safe_repo_df if not safe_repo_df.empty else pd.DataFrame({"Notice": ["No repositories"]})).to_excel(
            writer, sheet_name="Repositories", index=False
        )
        (lang_summary if not lang_summary.empty else pd.DataFrame({"Notice": ["No language data"]})).to_excel(
            writer, sheet_name="Languages", index=False
        )
        (health_df if not health_df.empty else pd.DataFrame({"Notice": ["No health data"]})).to_excel(
            writer, sheet_name="Health", index=False
        )

    return output.getvalue()


def generate_pdf_report(bundle: dict[str, Any]) -> bytes:
    """Generate a formatted PDF analytics report with KPIs, tables, and recommendations."""
    profile = bundle.get("profile", {})
    repo_df: pd.DataFrame = bundle.get("repo_df", pd.DataFrame())
    lang_summary: pd.DataFrame = bundle.get("language_analytics", {}).get("summary", pd.DataFrame())
    health_list: list[dict[str, Any]] = bundle.get("health_results", [])
    commit_summary = bundle.get("commit_summary", {})
    pr_summary = bundle.get("pr_summary", {})

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(30, 64, 175)
    pdf.cell(0, 12, _safe_text(f"RepoPulse Analytics Report - @{profile.get('login', 'user')}"), new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(
        0,
        6,
        _safe_text(
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | "
            f"Scope: {bundle.get('date_range_label', 'All accessible history')}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)

    # Profile Summary
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 8, "1. Profile & Activity Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)

    total_stars = int(repo_df["stars"].sum()) if not repo_df.empty else 0
    total_forks = int(repo_df["forks"].sum()) if not repo_df.empty else 0
    avg_health = (
        round(float(repo_df["health_score"].mean()), 1)
        if not repo_df.empty and "health_score" in repo_df.columns
        else "N/A"
    )
    kpis = [
        f"Name: {profile.get('name') or profile.get('login')}",
        f"Public Repos: {profile.get('public_repos', 0)} | Followers: {profile.get('followers', 0)} | Following: {profile.get('following', 0)}",
        f"Analyzed Repos: {len(repo_df)} | Total Stars: {total_stars} | Total Forks: {total_forks}",
        f"Commits Fetched: {commit_summary.get('total_commits', 0)} | Pull Requests Fetched: {pr_summary.get('total_prs', 0)}",
        f"PR Merge Rate: {pr_summary.get('merge_rate_pct', 'N/A')}% | Average Health Score: {avg_health}/100",
    ]
    for line in kpis:
        pdf.cell(0, 6, _safe_text(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Top Repositories Table
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "2. Top Analyzed Repositories", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(241, 245, 249)
    headers = [("Repository", 55), ("Language", 32), ("Stars", 20), ("Forks", 20), ("Commits", 25), ("Health", 25)]
    for title, width in headers:
        pdf.cell(width, 7, title, border=1, fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 9)
    if not repo_df.empty:
        for _, row in repo_df.head(15).iterrows():
            pdf.cell(55, 6, _safe_text(str(row.get("repo", ""))[:26]), border=1)
            pdf.cell(32, 6, _safe_text(str(row.get("primary_language") or "N/A")[:15]), border=1)
            pdf.cell(20, 6, str(row.get("stars", 0)), border=1)
            pdf.cell(20, 6, str(row.get("forks", 0)), border=1)
            pdf.cell(25, 6, str(row.get("commits", 0)), border=1)
            pdf.cell(25, 6, f"{row.get('health_score', 'N/A')}/100", border=1)
            pdf.ln()
    else:
        pdf.cell(177, 6, "No repositories available.", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Language Distribution
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "3. Programming Language Distribution", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    if not lang_summary.empty:
        for _, row in lang_summary.head(10).iterrows():
            pdf.cell(
                0,
                6,
                _safe_text(
                    f"- {row['language']}: {row['share_pct']}% ({int(row['bytes']):,} bytes, {int(row['repo_count'])} repos)"
                ),
                new_x="LMARGIN",
                new_y="NEXT",
            )
    else:
        pdf.cell(0, 6, "No language byte statistics available.", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Health Recommendations
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "4. Repository Health Recommendations", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for item in health_list[:10]:
        sugg = "; ".join(item["suggestions"]) if item["suggestions"] else "All core health checks passed."
        pdf.multi_cell(
            0,
            5,
            _safe_text(f"{item['repo']} ({item['total_score']}/100 - {item['grade']}): {sugg}"),
        )
        pdf.ln(1)

    return bytes(pdf.output())


def generate_markdown_report(bundle: dict[str, Any]) -> bytes:
    """Generate a shareable Markdown analytics summary report."""
    profile = bundle.get("profile", {})
    repo_df: pd.DataFrame = bundle.get("repo_df", pd.DataFrame())
    lang_summary: pd.DataFrame = bundle.get("language_analytics", {}).get("summary", pd.DataFrame())
    commit_summary = bundle.get("commit_summary", {})
    pr_summary = bundle.get("pr_summary", {})

    login = profile.get("login", "unknown")
    total_stars = int(repo_df["stars"].sum()) if not repo_df.empty else 0
    total_forks = int(repo_df["forks"].sum()) if not repo_df.empty else 0
    avg_health = (
        round(float(repo_df["health_score"].mean()), 1)
        if not repo_df.empty and "health_score" in repo_df.columns
        else "N/A"
    )

    lines = [
        f"# RepoPulse Analytics Report - @{login}",
        "",
        f"- **Scope:** {bundle.get('date_range_label', 'All accessible history')}",
        f"- **Public Repositories:** {profile.get('public_repos', 0)}",
        f"- **Followers / Following:** {profile.get('followers', 0)} / {profile.get('following', 0)}",
        f"- **Total Stars / Forks (Analyzed):** {total_stars} / {total_forks}",
        f"- **Commits / PRs Fetched:** {commit_summary.get('total_commits', 0)} / {pr_summary.get('total_prs', 0)}",
        f"- **Average Health Score:** {avg_health}/100",
        "",
        "## Top Repositories",
        "",
        "| Repository | Language | Stars | Forks | Health |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    if not repo_df.empty:
        for _, r in repo_df.head(10).iterrows():
            lines.append(
                f"| {r.get('repo')} | {r.get('primary_language')} | {r.get('stars', 0)} | "
                f"{r.get('forks', 0)} | {r.get('health_score', 'N/A')}/100 |"
            )
    if not lang_summary.empty:
        lines.extend(["", "## Top Languages", ""])
        for _, lrow in lang_summary.head(8).iterrows():
            lines.append(f"- **{lrow['language']}**: {lrow['share_pct']}% ({int(lrow['repo_count'])} repos)")

    return ("\n".join(lines) + "\n").encode("utf-8")


def generate_issues_csv_report(issue_df: pd.DataFrame) -> bytes:
    """Generate a UTF-8 CSV report of issue analytics."""
    if issue_df.empty:
        return b"repo,number,state,created_at,closed_at,time_to_close_hours\n"
    return _sanitize_dataframe_for_export(issue_df).to_csv(index=False).encode("utf-8")


def generate_prs_csv_report(pr_df: pd.DataFrame) -> bytes:
    """Generate a UTF-8 CSV report of pull request analytics."""
    if pr_df.empty:
        return b"repo,number,title,author,status,created_at,merged_at,time_to_merge_hours\n"
    return _sanitize_dataframe_for_export(pr_df).to_csv(index=False).encode("utf-8")
