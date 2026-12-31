"""Unit tests for generate_prs_csv_report."""

import pandas as pd

from services.report_generator import generate_prs_csv_report


def test_generate_prs_csv_report() -> None:
    empty = generate_prs_csv_report(pd.DataFrame())
    assert empty.startswith(b"repo,number,title")
    df = pd.DataFrame([{"repo": "demo", "number": 4, "title": "+SUM(A1:A2)", "status": "merged"}])
    csv_text = generate_prs_csv_report(df).decode("utf-8")
    assert "'+SUM(A1:A2)" in csv_text
