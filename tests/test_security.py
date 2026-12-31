"""Security regression tests for RepoPulse."""

from __future__ import annotations

from components.metrics import format_kpi_html


def test_kpi_html_escapes_xss_payloads():
    rendered = format_kpi_html("<script>alert(1)</script>", "42", "<img src=x onerror=alert(2)>")
    assert "<script>" not in rendered
    assert "<img" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "&lt;img src=x onerror=alert(2)&gt;" in rendered
