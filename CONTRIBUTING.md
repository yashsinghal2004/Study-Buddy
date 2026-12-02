# Contributing

```bash
make install        # backend (editable, dev tools) + frontend (npm ci)
pre-commit install
make check          # backend lint/types/tests/contract + frontend lint/types/tests/build
```

- Branch from `main`; keep PRs focused. Use conventional commit messages (`feat:`, `fix:`, `docs:`).
- Work lives in `backend/` or `frontend/`; CI runs only the affected component, plus the platform checks.
- **Changing the API?** Run `make openapi` and commit `backend/openapi.json` and
  `frontend/src/lib/api/schema.d.ts`. CI fails if either is stale.
- **Changing the schema?** Add a reversible Alembic migration (`cd backend && alembic revision -m ...`).
  CI checks the migrations against the models.
- New behaviour needs tests. Changes to prompts or quality gates must bump `PROMPT_VERSION` and keep
  `make eval` green.
- Never commit secrets. `.env` files are gitignored; CI runs gitleaks.
