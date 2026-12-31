"""Page 6: Explainable Repository Health Assessment."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.charts import chart_horizontal_bar
from components.metrics import get_plotly_template, kpi_card, require_analysis_data
from services.health_analyzer import HEALTH_WEIGHTS, compute_portfolio_adoption

st.title("Repository Health")
bundle = require_analysis_data()
if not bundle:
    st.stop()

health_results: list[dict] = bundle.get("health_results", [])
template = get_plotly_template()

if not health_results:
    st.info("No repository health assessments available.")
    st.stop()

with st.expander("Scoring Methodology (0-100 Scale)", expanded=False):
    st.markdown(
        f"""
        Each repository is scored transparently across 7 dimensions:
        - **Documentation ({HEALTH_WEIGHTS['documentation']} pts):** README presence, description, homepage/docs link.
        - **Recent Maintenance ({HEALTH_WEIGHTS['maintenance']} pts):** Recency of last push.
        - **License ({HEALTH_WEIGHTS['license']} pts):** Valid SPDX license file.
        - **Issue Management ({HEALTH_WEIGHTS['issue_management']} pts):** Ratio of resolved/closed issues.
        - **Pull Request Management ({HEALTH_WEIGHTS['pr_management']} pts):** Ratio of merged/closed PRs.
        - **Test Configuration ({HEALTH_WEIGHTS['test_configuration']} pts):** Presence of `tests/` directory or test runner config.
        - **CI/CD Configuration ({HEALTH_WEIGHTS['cicd_configuration']} pts):** Presence of `.github/workflows` or CI config.
        """
    )

scores_df = pd.DataFrame(
    [{"repo": h["repo"], "score": h["total_score"], "grade": h["grade"]} for h in health_results]
)
avg_score = round(float(scores_df["score"].mean()), 1)

c1, c2, c3 = st.columns(3)
with c1:
    kpi_card("Average Health Score", f"{avg_score}/100")
with c2:
    excellent = int((scores_df["score"] >= 80).sum())
    kpi_card("Healthy Repos (>=80)", excellent)
with c3:
    needs_work = int((scores_df["score"] < 50).sum())
    kpi_card("Needs Attention (<50)", needs_work)

adoption = bundle.get("portfolio_adoption") or compute_portfolio_adoption(health_results)
st.caption(
    f"Portfolio Standards Adoption: Docs **{adoption['docs_pct']}%** | "
    f"License **{adoption['license_pct']}%** | Tests **{adoption['tests_pct']}%** | CI/CD **{adoption['cicd_pct']}%**"
)

st.plotly_chart(
    chart_horizontal_bar(
        scores_df.head(15), x="score", y="repo", title="Repository Health Scores (0-100)", template=template
    ),
    width="stretch",
)

selected_repo = st.selectbox("Inspect Repository Health Breakdown", [h["repo"] for h in health_results])
selected = next(h for h in health_results if h["repo"] == selected_repo)

st.subheader(f"{selected['repo']} — {selected['total_score']}/100 ({selected['grade']})")
bd_rows = [
    {"Dimension": k.replace("_", " ").title(), "Score": v["score"], "Max Points": v["max"]}
    for k, v in selected["breakdown"].items()
]
bd_df = pd.DataFrame(bd_rows)
bd_df["Pct"] = (bd_df["Score"] / bd_df["Max Points"] * 100).round(1)
st.dataframe(bd_df, width="stretch", hide_index=True)
st.plotly_chart(chart_horizontal_bar(bd_df, x="Pct", y="Dimension", title=f"{selected['repo']} Dimension Attainment (%)", template=template, height=300), width="stretch")

if selected["unavailable_checks"]:
    st.warning("Unavailable checks (API data not accessible): " + ", ".join(selected["unavailable_checks"]))

if selected["suggestions"]:
    st.markdown("**Actionable Improvement Suggestions:**")
    for s in selected["suggestions"]:
        st.markdown(f"- {s}")
else:
    st.success("All evaluated health checks passed with no immediate gaps.")
