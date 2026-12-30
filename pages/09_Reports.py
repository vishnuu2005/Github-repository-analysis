"""Page 9: Exportable Analytics Reports (CSV, Excel, JSON, PDF)."""

from __future__ import annotations

import streamlit as st

from components.metrics import require_analysis_data
from services.report_generator import (
    generate_csv_report,
    generate_excel_report,
    generate_json_report,
    generate_pdf_report,
)

st.title("Reports")
bundle = require_analysis_data()
if not bundle:
    st.stop()

username = bundle["username"]
st.write(f"Export verified analytics for **@{username}** ({bundle['date_range_label']}).")

csv_bytes = generate_csv_report(bundle["repo_df"])
json_bytes = generate_json_report(bundle)
excel_bytes = generate_excel_report(bundle)
pdf_bytes = generate_pdf_report(bundle)

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.download_button(
        "Download CSV",
        data=csv_bytes,
        file_name=f"repopulse_{username}_repos.csv",
        mime="text/csv",
        width="stretch",
    )
with c2:
    st.download_button(
        "Download Excel (.xlsx)",
        data=excel_bytes,
        file_name=f"repopulse_{username}_report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
with c3:
    st.download_button(
        "Download JSON",
        data=json_bytes,
        file_name=f"repopulse_{username}_report.json",
        mime="application/json",
        width="stretch",
    )
with c4:
    st.download_button(
        "Download PDF Report",
        data=pdf_bytes,
        file_name=f"repopulse_{username}_report.pdf",
        mime="application/pdf",
        width="stretch",
    )

st.divider()
st.subheader("Report Preview (Repositories)")
st.dataframe(bundle["repo_df"].head(20), width="stretch", hide_index=True)
