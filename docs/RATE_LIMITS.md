# GitHub API Rate Limits & Caching

RepoPulse tracks three independent GitHub API rate-limit buckets:

- **Core**: REST endpoints for profiles, repositories, commits, pull requests, and issues.
- **Search**: Repository and code search endpoints.
- **GraphQL**: Annual contribution calendar and pinned repository queries.

## Reducing Quota Usage

- Provide a `GITHUB_TOKEN` in `.env` or Settings to raise Core limits from 60 to 5,000 requests/hour.
- Keep SQLite caching enabled (`use_cache=True`) to reuse recent responses within namespace TTLs.
- Limit `max_repos` and `max_pages_per_repo` in the sidebar when inspecting large accounts.
