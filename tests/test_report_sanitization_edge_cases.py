"""Edge-case tests for report sanitization and PDF text safety."""

from services.report_generator import _safe_text, sanitize_spreadsheet_cell


def test_all_formula_prefixes_are_neutralized() -> None:
    for prefix in ("=", "+", "-", "@", "\t", "\r"):
        val = f"{prefix}1+1"
        assert sanitize_spreadsheet_cell(val) == f"'{val}"
    assert sanitize_spreadsheet_cell("normal") == "normal"
    assert sanitize_spreadsheet_cell(42) == 42


def test_pdf_unicode_punctuation_normalization() -> None:
    raw = "RepoPulse — Fast • Clean → Reliable"
    assert _safe_text(raw) == "RepoPulse - Fast * Clean -> Reliable"
