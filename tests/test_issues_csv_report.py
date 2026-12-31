"""Unit tests for generate_issues_csv_report."""

import pandas as pd

from services.report_generator import generate_issues_csv_report


def test_generate_issues_csv_report() -> None:
    empty = generate_issues_csv_report(pd.DataFrame())
    assert empty.startswith(b"repo,number,state")
    df = pd.DataFrame([{"repo": "=CMD()", "number": 1, "state": "open"}])
    csv_text = generate_issues_csv_report(df).decode("utf-8")
    assert "'=CMD()" in csv_text
