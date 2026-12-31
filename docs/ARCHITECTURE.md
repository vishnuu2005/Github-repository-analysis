# RepoPulse Architecture

## Layer Overview

1. **UI Layer (`app.py`, `pages/`, `components/`)**: Streamlit multi-page dashboard, KPI cards, sidebar controls, and Plotly chart builders.
2. **Orchestration (`services/analytics_orchestrator.py`)**: Coordinates user profile retrieval, concurrent repository inspection, and analyzer aggregation.
3. **API Client (`services/github_api.py`)**: Handles GitHub REST v3 & GraphQL v4 requests, retries, conditional ETags, and rate-limit buckets.
4. **Domain Analyzers (`services/*_analyzer.py`)**: Pure transformation modules for commits, pull requests, issues, languages, and health scoring.
5. **Persistence (`database/cache.py`)**: SQLite-backed API response cache with TTLs and analysis history snapshots.
6. **Utilities (`utils/`)**: Configuration loading, input validation, and secret-redacting logging.
