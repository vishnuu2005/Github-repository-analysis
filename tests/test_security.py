"""Security regression tests for RepoPulse."""

from __future__ import annotations

from components.metrics import format_kpi_html
from utils.logger import redact_secrets


def test_kpi_html_escapes_xss_payloads():
    rendered = format_kpi_html("<script>alert(1)</script>", "42", "<img src=x onerror=alert(2)>")
    assert "<script>" not in rendered
    assert "<img" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "&lt;img src=x onerror=alert(2)&gt;" in rendered


def test_redact_secrets_covers_basic_and_query_tokens():
    msg = "GET https://api.github.com/user?access_token=secret123 Basic dXNlcjpwYXNz ghs_AbCdEf1234567890"
    redacted = redact_secrets(msg)
    assert "secret123" not in redacted
    assert "dXNlcjpwYXNz" not in redacted
    assert "ghs_AbCdEf1234567890" not in redacted
    assert "REDACTED" in redacted


def test_github_client_rejects_path_traversal(temp_cache):
    import pytest

    from services.github_api import GitHubClient

    client = GitHubClient(token=None, cache=temp_cache)
    with pytest.raises(ValueError):
        client.get_user_profile("../etc")
    with pytest.raises(ValueError):
        client.get_repo_commits("octocat", "..")


def test_csv_formula_injection_is_neutralized():
    import pandas as pd

    from services.report_generator import generate_csv_report

    df = pd.DataFrame([{"repo": "=CMD|'/C calc'!A0", "description": "+SUM(A1:A2)", "stars": 1}])
    csv_text = generate_csv_report(df).decode("utf-8")
    assert "'=CMD" in csv_text
    assert "'+SUM" in csv_text


def test_api_base_url_enforces_https():
    import pytest

    from utils.config import validate_api_base_url

    assert validate_api_base_url("https://api.github.com/") == "https://api.github.com"
    assert validate_api_base_url("http://localhost:8080") == "http://localhost:8080"
    with pytest.raises(ValueError):
        validate_api_base_url("http://api.github.com")


def test_github_api_error_masks_tokens():
    from services.github_api import GitHubAPIError

    err = GitHubAPIError("Failed with Bearer ghp_SecretToken1234567890", status_code=500)
    assert "ghp_SecretToken1234567890" not in str(err)
    assert "REDACTED" in str(err)


def test_remaining_client_endpoints_validate_inputs(temp_cache):
    import pytest

    from services.github_api import GitHubClient

    client = GitHubClient(token=None, cache=temp_cache)
    with pytest.raises(ValueError):
        client.get_user_repos("../bad")
    with pytest.raises(ValueError):
        client.get_repo_pulls("octocat", "..")
    with pytest.raises(ValueError):
        client.get_repo_issues("octocat", "..")
    with pytest.raises(ValueError):
        client.get_repo_contributors("octocat", "..")
    with pytest.raises(ValueError):
        client.get_repo_health_signals("octocat", "..")
