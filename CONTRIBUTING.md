# Contributing to RepoPulse

## Local Development Setup

```bash
python -m venv .venv
pip install -r requirements.txt
```

## Quality Checks

Run the linter and test suite before opening a pull request:

```bash
ruff check .
pytest -v
```

## Pull Request Guidelines

- Keep changes focused and accompanied by unit tests in `tests/`.
- Follow Conventional Commits for commit titles (`feat:`, `fix:`, `docs:`, `test:`, `perf:`).
- Never commit `.env` files, personal tokens, or local SQLite databases.
