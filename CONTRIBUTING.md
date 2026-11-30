# Contributing

```bash
pip install -e ".[dev]"
pre-commit install
make check          # lint, types, tests, offline evals - the same gates CI runs
```

- Branch from `main`; keep PRs focused. Use conventional commit messages (`feat:`, `fix:`, `docs:`).
- New behaviour needs tests. Changes to prompts or quality gates must bump `PROMPT_VERSION` and
  keep `make eval` green.
- Never commit secrets. `.env` is gitignored; CI runs gitleaks.
