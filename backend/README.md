# Study Buddy API

FastAPI service: RAG-grounded quiz generation, server-side grading, FSRS spaced repetition, evals, and a
read-only MCP server. The product overview is in the [root README](../README.md); design decisions are in
[docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```bash
pip install -e ".[dev]"
cp .env.example .env                     # GROQ_API_KEY, or LLM_PROVIDER=fake for offline
study-buddy-api                          # http://localhost:8000, docs at /docs
ruff check . && ruff format --check . && mypy && pytest --cov
python scripts/export_openapi.py         # regenerate openapi.json (the frontend's contract)
study-buddy-eval --provider fake --judge # offline quality gates
alembic upgrade head                     # when DB_CREATE_SCHEMA=false (Postgres)
```

```
src/study_buddy/
  api/
    app.py          application factory (wiring only)
    routers/        health, auth, account, documents, quizzes, progress
    deps.py         settings / service / current-user dependencies
    middleware.py   request id, rate limit, metrics, access log
    errors.py       the single error envelope
    schemas.py      HTTP contract (answers are never serialised before grading)
  services.py       user-scoped application service
  auth/             scrypt hashing, JWT, register/login/change password
  generation/       prompts, structured schemas, quality gates, guardrails, grading
  rag/              ingestion, chunking, hybrid retrieval, reranking
  learning/         FSRS-4.5 and SM-2 behind one scheduler
  llm/              provider protocol, Groq, deterministic fake, retry wrapper
  persistence/      SQLAlchemy repository (SQLite / Postgres)
  observability/    JSON logs, Prometheus metrics, OpenTelemetry
  evals/            eval runner and CLI
  mcp_server.py     read-only MCP tools
migrations/         Alembic (checked against the models, reversible)
evals/datasets/     golden corpus, generation and prompt-injection cases
tests/              unit + integration
scripts/            export_openapi.py
```
