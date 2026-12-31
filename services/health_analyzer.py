"""Explainable repository health scoring service (0-100 scale)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from utils.validators import parse_iso_datetime

HEALTH_WEIGHTS = {
    "documentation": 20,
    "license": 15,
    "maintenance": 20,
    "issue_management": 15,
    "pr_management": 10,
    "test_configuration": 10,
    "cicd_configuration": 10,
}


def assess_repository_health(
    repo: dict[str, Any],
    detail: dict[str, Any],
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Compute an explainable 0-100 health score for a repository.

    Distinguishes unavailable API checks from zero-score checks and produces
    actionable recommendations.
    """
    now = reference_time or datetime.now(timezone.utc)
    suggestions: list[str] = []
    unavailable: list[str] = []
    signals = detail.get("health_signals") or {}
    signals_available = bool(signals.get("available", False))

    # 1. Documentation (20 pts): README (12) + description (5) + homepage/docs (3)
    doc_score = 0
    has_readme = signals.get("has_readme")
    if has_readme is True:
        doc_score += 12
    elif has_readme is None:
        unavailable.append("README check (repository contents unavailable)")
    else:
        suggestions.append("Add a comprehensive README.md with setup, usage, and architecture notes.")

    if (repo.get("description") or "").strip():
        doc_score += 5
    else:
        suggestions.append("Add a concise repository description.")

    if (repo.get("homepage") or "").strip():
        doc_score += 3

    # 2. License availability (15 pts)
    license_info = repo.get("license")
    if license_info and license_info.get("spdx_id") not in (None, "NOASSERTION"):
        license_score = 15
        license_name = license_info.get("spdx_id") or license_info.get("name")
    elif license_info:
        license_score = 8
        license_name = license_info.get("name") or "Custom"
        suggestions.append("Use a standard SPDX license identifier (e.g. MIT, Apache-2.0).")
    else:
        license_score = 0
        license_name = "None"
        suggestions.append("Add an open-source LICENSE file to clarify usage rights.")

    # 3. Recent maintenance activity (20 pts)
    pushed_dt = parse_iso_datetime(repo.get("pushed_at")) or parse_iso_datetime(repo.get("updated_at"))
    if pushed_dt is None:
        maint_score = 0
        unavailable.append("Last push timestamp unavailable")
        days_since_push = None
    else:
        days_since_push = max((now - pushed_dt).days, 0)
        if days_since_push <= 30:
            maint_score = 20
        elif days_since_push <= 90:
            maint_score = 15
        elif days_since_push <= 180:
            maint_score = 10
        elif days_since_push <= 365:
            maint_score = 5
            if not repo.get("archived"):
                suggestions.append("Repository has not been updated in over 6 months; review open work.")
        else:
            maint_score = 0
            if not repo.get("archived"):
                suggestions.append("Repository appears stale (>1 year since last push); archive or update.")

    # 4. Issue management (15 pts)
    issues_res = detail.get("issues")
    if hasattr(issues_res, "available"):
        issues_avail, issue_items = issues_res.available, issues_res.items
    elif isinstance(issues_res, dict):
        issues_avail, issue_items = issues_res.get("available", False), issues_res.get("items", [])
    else:
        issues_avail, issue_items = False, []

    if not repo.get("has_issues", True):
        issue_score = 8  # Neutral if issues are intentionally disabled
    elif not issues_avail:
        issue_score = 0
        unavailable.append("Issue history unavailable")
    elif not issue_items:
        issue_score = 12  # No backlog
    else:
        closed_issues = sum(1 for i in issue_items if i.get("state") == "closed")
        ratio = closed_issues / len(issue_items)
        issue_score = round(15 * ratio)
        if ratio < 0.5:
            suggestions.append("Triage and close stale issues to improve issue resolution ratio.")

    # 5. Pull request management (10 pts)
    pulls_res = detail.get("pulls")
    if hasattr(pulls_res, "available"):
        pulls_avail, pull_items = pulls_res.available, pulls_res.items
    elif isinstance(pulls_res, dict):
        pulls_avail, pull_items = pulls_res.get("available", False), pulls_res.get("items", [])
    else:
        pulls_avail, pull_items = False, []

    if not pulls_avail:
        pr_score = 0
        unavailable.append("Pull request history unavailable")
    elif not pull_items:
        pr_score = 7  # Solo/direct-commit repos aren't heavily penalized
    else:
        merged_or_closed = sum(1 for p in pull_items if p.get("merged_at") or p.get("state") == "closed")
        pr_ratio = merged_or_closed / len(pull_items)
        pr_score = round(10 * pr_ratio)
        if pr_ratio < 0.6:
            suggestions.append("Review and merge or close pending pull requests.")

    # 6. Test configuration (10 pts)
    has_tests = signals.get("has_tests")
    if not signals_available or has_tests is None:
        test_score = 0
        unavailable.append("Test directory/config check unavailable")
    elif has_tests:
        test_score = 10
    else:
        test_score = 0
        suggestions.append("Add automated tests (e.g., a tests/ directory with pytest/jest).")

    # 7. CI/CD configuration (10 pts)
    has_ci = signals.get("has_ci")
    if not signals_available or has_ci is None:
        ci_score = 0
        unavailable.append("CI/CD workflow check unavailable")
    elif has_ci:
        ci_score = 10
    else:
        ci_score = 0
        suggestions.append("Configure CI/CD (e.g., .github/workflows/ci.yml) for automated checks.")

    total_score = doc_score + license_score + maint_score + issue_score + pr_score + test_score + ci_score
    if total_score >= 80:
        grade = "Excellent"
    elif total_score >= 60:
        grade = "Good"
    elif total_score >= 40:
        grade = "Fair"
    else:
        grade = "Needs Attention"

    return {
        "repo": repo["name"],
        "total_score": int(total_score),
        "grade": grade,
        "is_archived": bool(repo.get("archived", False)),
        "license_name": license_name,
        "days_since_push": days_since_push,
        "breakdown": {
            "documentation": {"score": doc_score, "max": HEALTH_WEIGHTS["documentation"]},
            "license": {"score": license_score, "max": HEALTH_WEIGHTS["license"]},
            "maintenance": {"score": maint_score, "max": HEALTH_WEIGHTS["maintenance"]},
            "issue_management": {"score": issue_score, "max": HEALTH_WEIGHTS["issue_management"]},
            "pr_management": {"score": pr_score, "max": HEALTH_WEIGHTS["pr_management"]},
            "test_configuration": {"score": test_score, "max": HEALTH_WEIGHTS["test_configuration"]},
            "cicd_configuration": {"score": ci_score, "max": HEALTH_WEIGHTS["cicd_configuration"]},
        },
        "unavailable_checks": unavailable,
        "suggestions": suggestions,
    }


def compute_portfolio_adoption(health_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute portfolio-wide adoption rates for docs, licenses, tests, and CI/CD."""
    total = len(health_results)
    if total == 0:
        return {"total_repos": 0, "license_pct": 0.0, "tests_pct": 0.0, "cicd_pct": 0.0, "docs_pct": 0.0}
    docs_ok = sum(1 for h in health_results if h["breakdown"]["documentation"]["score"] >= 12)
    lic_ok = sum(1 for h in health_results if h["breakdown"]["license"]["score"] > 0)
    tests_ok = sum(1 for h in health_results if h["breakdown"]["test_configuration"]["score"] > 0)
    ci_ok = sum(1 for h in health_results if h["breakdown"]["cicd_configuration"]["score"] > 0)
    return {
        "total_repos": total,
        "docs_pct": round((docs_ok / total) * 100.0, 1),
        "license_pct": round((lic_ok / total) * 100.0, 1),
        "tests_pct": round((tests_ok / total) * 100.0, 1),
        "cicd_pct": round((ci_ok / total) * 100.0, 1),
    }


def summarize_health_grades(health_results: list[dict[str, Any]]) -> dict[str, int]:
    """Count repositories in each health grade bucket."""
    counts = {"Excellent": 0, "Good": 0, "Fair": 0, "Needs Attention": 0}
    for item in health_results:
        grade = item.get("grade")
        if grade in counts:
            counts[grade] += 1
    return counts


def collect_top_recommendations(
    health_results: list[dict[str, Any]],
    limit: int = 5,
) -> list[tuple[str, int]]:
    """Aggregate and rank the most common repository health recommendations."""
    counts: dict[str, int] = {}
    for item in health_results:
        for sugg in item.get("suggestions") or []:
            counts[sugg] = counts.get(sugg, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]


def health_score_to_badge_label(score: int | float) -> str:
    """Map a 0-100 health score to a concise status badge label."""
    if score >= 75:
        return "Healthy"
    if score >= 50:
        return "Needs Attention"
    return "At Risk"
