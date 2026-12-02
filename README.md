# Study Buddy

[![Backend](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/backend.yml/badge.svg)](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/backend.yml)
[![Frontend](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/frontend.yml/badge.svg)](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/frontend.yml)
[![Platform](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/platform.yml/badge.svg)](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/platform.yml)

A production-style LLM product that generates **quizzes grounded in your own notes**, grades them
server-side, and schedules reviews with **spaced repetition**. It covers the full lifecycle of an LLM
product: retrieval, structured generation, quality gates, evaluation, observability and delivery, behind
a real web app.

<img src="docs/images/buddy_ui.png" alt="Quiz interface (previous UI)" width="100%">

## Repository layout

A monorepo with two deployable apps, the infrastructure that runs them, and shared docs.

```
backend/     FastAPI service (Python 3.12): API, RAG, generation, grading, scheduling, evals, MCP
frontend/    Next.js 16 web app (TypeScript): the only thing a browser talks to
deploy/
  k8s/       Kustomize base + overlays (demo: SQLite single replica, production: Postgres/Redis/auth)
  monitoring/  Prometheus SLO alerts and a Grafana dashboard
docs/        Architecture decisions, images
.github/     CI per component (backend, frontend, platform), Dependabot, CODEOWNERS, PR template
docker-compose.yml        dev/demo stack            docker-compose.prod.yml  production-like override
Jenkinsfile               builds both images, bumps tags in the demo overlay for ArgoCD
```

```mermaid
flowchart LR
    B[Browser] -->|HTTPS, httpOnly session cookie| W[Next.js web<br/>RSC + BFF /api proxy]
    W -->|Bearer token added server-side| A[FastAPI API]
    A --> S[StudyBuddyService]
    S --> R[Hybrid retriever + reranker]
    S --> G[QuestionGenerator + quality gates + guardrails]
    G --> L[LLM provider<br/>Groq / fake]
    S --> D[(SQLite / Postgres)]
    A -.-> RD[(Redis rate limit)]
    A -.-> O[OpenTelemetry]
    A --> M[/metrics → Prometheus → Grafana/]
    MCP[MCP server, read-only] --> S
```

**Why the browser never talks to the API.** The web app owns the session: login stores the API token in an
`httpOnly` cookie and a small server-side proxy (`/api/*` → backend `/v1/*`) attaches it. JavaScript can't
read the token, so XSS can't steal it; there is no CORS to configure; and the API stays on a private network.
Mutating proxy calls also check `Origin` as CSRF defence in depth.

**Why the types are generated.** `backend/openapi.json` is the contract. `npm run gen:api` turns it into
`frontend/src/lib/api/schema.d.ts`; CI fails if either is stale, so a backend change that breaks the UI
fails the build instead of production.

## Quick start

```bash
# Everything in Docker (no API key needed with the fake provider)
LLM_PROVIDER=fake docker compose up --build          # http://localhost:3000
```

Or run the two apps directly (Python 3.12+, Node 22+):

```bash
make install                      # backend editable install + frontend npm ci
cp backend/.env.example backend/.env      # add GROQ_API_KEY, or set LLM_PROVIDER=fake
cp frontend/.env.example frontend/.env.local
make dev-api                      # API on :8000   (OpenAPI docs at /docs)
make dev-web                      # web on :3000
```

Production-like (Postgres, Redis, migrations, accounts, Prometheus, Grafana):

```bash
POSTGRES_PASSWORD=... JWT_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(48))") make up-prod
```

`make help` lists everything; `make check` runs every gate (backend lint/types/tests/contract, frontend
lint/types/tests/build).

## What the product does

| Screen | What a student gets |
|---|---|
| **Today** | What to review right now (spaced repetition), one-click review at an adaptive difficulty, recent quizzes; a three-step welcome for new users |
| **New quiz** | Topic, source (general knowledge or one of their notes), options; questions stream in with live progress and a cancel button |
| **Quiz** | Bookmarkable URL, answers survive a refresh, "N of M answered" progress, missed questions explained first, retake or an easier/similar/harder follow-up |
| **Quizzes** | Full history with the latest score for each |
| **Notes** | Upload PDF/TXT/MD with client-side validation, "Quiz me", delete with confirmation |
| **Progress** | Average per topic, when each is due, practise button |
| **Settings** | Change password, sign out, **delete account and all data** |

Accessible by default: skip link, labelled form controls, keyboard-operable quiz, `aria-live` progress,
reduced-motion support, light/dark from the OS, mobile bottom navigation.

## Backend: what makes it more than a prompt wrapper

| Concern | What is implemented | Where (`backend/src/study_buddy/`) |
|---|---|---|
| **RAG** | PDF/TXT/MD ingestion, overlap chunking, hybrid retrieval (BM25 + optional dense, Reciprocal Rank Fusion), optional cross-encoder reranker | `rag/` |
| **Reliable structured output** | Schema-constrained generation; lenient drafts promoted to strict models, so one bad question never discards a batch | `generation/`, `domain/` |
| **Quality gates** | Validation, near-duplicate rejection, answer-grounding check, automatic top-up rounds | `generation/quality.py` |
| **Evaluation** | Golden datasets, hit@k / MRR / context precision, LLM-as-judge incl. faithfulness, prompt-injection eval, CI gates (offline per PR, live model nightly) | `evals/`, `backend/evals/datasets/` |
| **Security** | Multi-user JWT auth with per-user isolation enforced in the repository, scrypt hashing, answers never leave the server, rate limiting (Redis across replicas), upload limits, prompt-injection guardrails, non-root images, secret and image scanning | `auth/`, `api/`, `generation/guardrails.py` |
| **Learning science** | FSRS-4.5 per user and topic (SM-2 selectable) | `learning/` |
| **Observability** | JSON logs with request ids, Prometheus metrics, OpenTelemetry traces (GenAI conventions), SLO burn-rate alerts, Grafana | `observability/`, `deploy/monitoring/` |
| **Interoperability** | Read-only MCP server (search notes, what is due) for Claude Desktop, Cursor and agents | `mcp_server.py` |
| **Data lifecycle** | Alembic migrations (checked against the models, reversible), per-document delete, full account erasure | `migrations/`, `persistence/` |

Backend layering: `api/routers → services → (generation, rag, learning, persistence) → llm`; nothing
below the API imports FastAPI. Details and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/v1/config` | Public: is login required, is sign-up open |
| POST | `/v1/auth/register`, `/v1/auth/login`, `/v1/auth/password` | Accounts (only when `AUTH_ENABLED=true`) |
| GET | `/v1/me` | Who am I |
| POST | `/v1/account/delete` | Erase the account and all of its data (re-authenticates with the password) |
| POST / GET / DELETE | `/v1/documents`, `/v1/documents/{id}` | Notes |
| POST / GET | `/v1/quizzes`, `/v1/quizzes/stream` (SSE), `/v1/quizzes` (history), `/v1/quizzes/{id}` | Quizzes |
| POST | `/v1/quizzes/{id}/grade` | Grade server-side, update the review schedule |
| GET | `/v1/progress` | Per topic accuracy, due flag, source notes |
| GET | `/health/live`, `/health/ready`, `/metrics` | Operations |

Errors share one contract: `{"error": {"code", "message", "request_id"}}`.

### Configuration

Backend settings are environment variables (`backend/.env.example`, `backend/src/study_buddy/config.py`).
Optional extras: `.[dense]` (embeddings + reranker), `.[otel]`, `.[redis]`, `.[postgres]`, `.[mcp]`.
Frontend settings are server-side only (`frontend/.env.example`): `BACKEND_URL`, `BACKEND_API_KEY`,
`COOKIE_SECURE` (set `true` behind HTTPS).

### Quality engineering

```bash
make check-backend     # ruff, mypy, pytest (coverage gate 85%), OpenAPI contract is current
make check-frontend    # eslint, tsc, vitest, next build
make eval              # retrieval + pipeline + guardrail evals, no API key (fake provider)
```

CI runs the offline evals on every PR. **Honest scope note:** the offline run uses a deterministic fake
provider, so it validates the pipeline and retrieval, not model quality. The `evals-live` job measures the real
model on `main` and nightly when a `GROQ_API_KEY` secret exists. The golden datasets are small (12 retrieval
cases, 22 guardrail cases) and written alongside the code: they are regression suites, not benchmarks.

## Deployment

GitHub Actions validates each component (`backend.yml`, `frontend.yml`) and the whole (`platform.yml`: build
both images, Trivy scan, end-to-end smoke test through the web app, compose and Kustomize validation,
Prometheus rules, gitleaks). On `main`, Jenkins builds `study-buddy` and `study-buddy-web`, pushes immutable
`vN` tags, commits them into `deploy/k8s/overlays/demo/kustomization.yaml`, and ArgoCD syncs.

- **Demo overlay** (`overlays/demo`): SQLite on an `emptyDir`, one replica, no accounts.
- **Production overlay** (`overlays/production`): Postgres, Redis, accounts, an Argo `PreSync` migration Job,
  HPA. Needs the Secret shown in `deploy/k8s/secrets.example.yaml`.

**Action needed once:** point the ArgoCD application's source path at `deploy/k8s/overlays/demo` (it used
`manifests/`). Validate locally with `kubectl kustomize deploy/k8s/overlays/demo`.

<img src="docs/images/jenkins_pipeline.png" alt="Jenkins pipeline" width="100%">
<img src="docs/images/argocd_dashboard.png" alt="ArgoCD" width="100%">

Demo video of the previous version: https://www.youtube.com/watch?v=ukjcY50lZ7E

## Known limitations

- **Auth** is email + password with JWTs: no refresh tokens, email verification, password *reset* (needs an
  email provider) or SSO. Changing a password does not revoke tokens already issued.
- **Retrieval indexes** are rebuilt in memory per process. pgvector/Qdrant is the next step once notes or
  replicas grow; at this scale it would add operations without changing quality.
- **Quiz results** are shown after grading but not stored per question, so reopening a past quiz starts it
  fresh (the history list shows the latest score).
- **FSRS** uses the published default weights, not ones fitted to your history; mapping a quiz percentage to
  FSRS grades is a heuristic.
- **Streaming** is per accepted question (one LLM call returns a batch), not token by token.
- **Guardrails** are heuristic pattern checks (measured by an eval), not a guarantee against injection.
  The grounding check is lexical. Scanned PDFs need OCR first.
- **Upgrading an old SQLite file** from the single-user version: recreate it (no in-place data migration from
  that schema). Later schema changes ship as Alembic migrations.
- Not verified in this environment: Docker image builds, the Postgres CI job, and a live ArgoCD sync (they run
  in CI / on your cluster).
