# RepoPulse — GitHub Repository Analytics Dashboard

**RepoPulse** is a production-ready GitHub Repository & Developer Analytics Dashboard built with Python, Streamlit, Pandas, Plotly, SQLite, and the GitHub REST & GraphQL APIs.

![RepoPulse Dashboard Preview](assets/repopulse-preview.svg)

## Features

- **GitHub Profile Analysis:** Profile metadata, account age, followers/following, total stars & forks, recent push events, and contribution calendar.
- **Repository Analytics:** Search, filter, sort, and inspect commits, open/closed/merged PRs, open/closed issues, contributors, size, license, and default branch.
- **Commit Analytics:** Daily/weekly/monthly trends, weekday-by-hour activity heatmap, repository & contributor breakdowns, and explicit history-completeness indicators.
- **Pull Request Analytics:** Paginated `/pulls` data (strictly separated from issues), merge rate, average time to merge, trends over time, and contributor stats.
- **Programming Language Analytics:** Byte-level language distribution, repository counts, and per-repository composition charts.
- **Explainable Repository Health (0–100):** Transparent scoring across Documentation, License, Maintenance, Issues, PRs, Tests, and CI/CD, with actionable recommendations.
- **Developer Activity Dashboard:** Contribution calendar (via GraphQL when authenticated), consistency metrics, and language activity.
- **Repository Comparison:** Side-by-side comparison of up to 5 repositories.
- **Exportable Reports:** Download CSV, multi-sheet Excel (`.xlsx`), JSON, and formatted PDF reports.
- **Dark & Light Themes + SQLite Caching:** Persistent response caching and analysis history with zero-token-leak logging.

## Architecture

```mermaid
flowchart LR
    UI["Streamlit UI (app.py + 10 Pages)"] --> Orch["Analytics Orchestrator"]
    Orch --> GH["GitHubClient (REST + GraphQL)"]
    Orch --> Analyzers["Commit / PR / Language / Health Analyzers"]
    GH --> Cache["SQLite Cache & History (repopulse_cache.db)"]
    GH --> API["GitHub REST & GraphQL APIs"]
    Analyzers --> Reports["Report Generator (CSV / XLSX / JSON / PDF)"]
```

## Technology Stack

- **Frontend:** Streamlit
- **Data Processing:** Pandas
- **Visualizations:** Plotly
- **APIs:** GitHub REST v3 & GraphQL v4 (`requests`)
- **Storage:** SQLite (`sqlite3`)
- **Exports:** `openpyxl` (Excel), `fpdf2` (PDF)
- **Testing & Linting:** `pytest`, `ruff`
- **Deployment:** Docker, Docker Compose, GitHub Actions

## Installation

```bash
git clone <your-repo-url>
cd RepoPulse
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## GitHub Token Configuration

RepoPulse works out-of-the-box for public accounts without a token (60 requests/hour). For higher rate limits (5,000 requests/hour), GraphQL contribution calendars, and authorized private repository access:

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Add your GitHub Personal Access Token to `.env`:
   ```env
   GITHUB_TOKEN=ghp_your_token_here
   ```
   Never commit `.env` to version control.

## Usage

```bash
streamlit run app.py
```

Open `http://localhost:8501`, enter any GitHub username (e.g., `vishnuu2005`) in the sidebar, and click **Analyze Account**.

## Docker Deployment

```bash
cp .env.example .env
docker compose up --build -d
```

The dashboard will be available at `http://localhost:8501`.

## Testing & Linting

```bash
ruff check .
pytest -v
```

## API Limitations

- Unauthenticated GitHub REST requests are limited to 60 requests/hour per IP.
- GitHub's GraphQL `contributionsCollection` requires an authenticated `GITHUB_TOKEN`.
- Public events (`/users/{username}/events/public`) are retained by GitHub for approximately 90 days.
- Very large repositories may be bounded by the configurable pagination depth in the sidebar to preserve rate limits.

## Future Enhancements

- Organization-wide team analytics and cross-org comparisons
- Scheduled background snapshots and trend alerts
- Commit sentiment and Conventional Commits classification
