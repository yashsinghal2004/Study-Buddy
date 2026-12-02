## What and why

## How it was tested

- [ ] `make check` passes (backend lint, types, tests, evals; frontend lint, types, tests, build)
- [ ] API change? `make openapi` was run and `backend/openapi.json` + `frontend/src/lib/api/schema.d.ts` are committed
- [ ] Schema change? An Alembic migration is included and reversible
- [ ] User-facing change? Checked on a phone-sized screen and with the keyboard only
