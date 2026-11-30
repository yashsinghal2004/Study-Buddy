# Study Buddy

[![CI](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/ci.yml/badge.svg)](https://github.com/yashsinghal2004/Study-Buddy/actions/workflows/ci.yml)

A production-style LLM application that generates **quizzes grounded in your own notes**, grades them
server-side, and schedules reviews with **spaced repetition**. Built to demonstrate the full lifecycle
of an LLM product: retrieval, structured generation, quality gates, evaluation, observability and
delivery.

<img src="buddy_ui.png" alt="Quiz interface" width="100%">

## What makes it more than a prompt wrapper

| Concern | What is implemented | Where |
|---|---|---|
| **RAG** | PDF/TXT/MD ingestion, sentence-aware chunking with overlap, hybrid retrieval (BM25 + optional dense embeddings fused with Reciprocal Rank Fusion) | `rag/` |
| **Reliable structured output** | Native schema-constrained generation; lenient model-facing drafts promoted to strict domain models, so one bad question never discards a batch | `generation/`, `domain/` |
| **Quality gates** | Per-question validation, near-duplicate rejection, answer-grounding check against retrieved context, automatic top-up rounds | `generation/quality.py` |
| **Evaluation** | Golden datasets, retrieval metrics (hit@k, MRR), pipeline metrics, optional LLM-as-judge rubric, CI gate that fails on regression | `evals/`, `evals/datasets/` |
| **Resilience** | Retry with exponential backoff, provider abstraction (`LLMClient` protocol), deterministic offline provider | `llm/` |
| **Observability** | Structured JSON logs with request-id correlation, Prometheus metrics (HTTP, LLM latency, tokens, question outcomes), liveness/readiness probes | `observability/`, `/metrics` |
| **Security** | Answers never leave the server, optional API-key auth (constant-time compare), per-IP rate limiting, upload size/type limits, prompt-injection-aware prompts, non-root container, secret scanning, image scanning | `api/`, `Dockerfile`, CI |
| **Learning science** | SM-2 spaced repetition per topic with due-for-review tracking | `learning/sm2.py` |
| **Delivery** | GitHub Actions (lint, types, tests, evals, audit, image build + Trivy + smoke test), Docker multi-stage build, Kubernetes manifests with probes/limits/HPA, Jenkins + ArgoCD GitOps | `.github/`, `manifests/`, `Jenkinsfile` |

## Architecture

```mermaid
flowchart LR
    UI[Streamlit UI] -->|HTTP| API[FastAPI]
    API --> SVC[StudyBuddyService]
    SVC --> RET[Hybrid retriever<br/>BM25 + dense, RRF]
    SVC --> GEN[QuestionGenerator]
    GEN --> LLM[ResilientLLM<br/>retry + metrics]
    LLM --> P{{Groq / Fake provider}}
    GEN --> QG[Quality gates<br/>validate, dedupe, ground]
    SVC --> DB[(SQLite / any SQLAlchemy DB)]
    SVC --> SM2[SM-2 scheduler]
    API --> PROM[/metrics/]
```

Layering rule: `api → services → (generation, rag, learning, persistence) → llm`. Nothing below the API
imports FastAPI or Streamlit; the LLM provider is injected behind a protocol. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for design decisions and trade-offs.

## Quick start

Requires Python 3.12+.

```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                                  # add GROQ_API_KEY (or set LLM_PROVIDER=fake)

study-buddy-api      # http://localhost:8000  (OpenAPI docs at /docs)
study-buddy-ui       # http://localhost:8501  (in a second terminal)
```

No API key? `LLM_PROVIDER=fake` runs the entire stack offline with a deterministic provider.

### Docker

```bash
docker compose up --build        # API :8000, UI :8501
```

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/documents` | Upload and index a PDF/TXT/MD |
| POST | `/v1/quizzes` | Generate a quiz (optionally grounded with `document_id`) |
| POST | `/v1/quizzes/{id}/grade` | Grade answers server-side, update the review schedule |
| GET | `/v1/progress` | Per-topic accuracy and due-for-review flags |
| GET | `/health/live`, `/health/ready`, `/metrics` | Operations |

Errors share one contract: `{"error": {"code", "message", "request_id"}}`.

## Quality engineering

```bash
make check        # ruff + mypy + pytest (coverage gate 85%) + offline evals
make eval         # retrieval + pipeline evals, no API key needed
make eval-live    # real model + LLM-as-judge (needs GROQ_API_KEY)
```

The eval suite runs two things:

1. **Retrieval** against a labelled corpus (`evals/datasets`): hit@1, hit@3, MRR.
2. **Generation pipeline**: acceptance, duplicate, invalid and ungrounded rates, grounded-answer rate,
   latency and token use, plus an optional LLM-as-judge rubric (correctness, clarity, difficulty fit).

CI runs the offline variant on every PR and fails below the thresholds. **Honest scope note:** the offline
run uses the deterministic fake provider, so it validates the *pipeline and retrieval*, not model quality.
Run `make eval-live` to measure the real model and record the numbers for your own model/prompt version
(reports are written to `eval_reports/`, tagged with the prompt version).

## Configuration

All settings are environment variables (see `.env.example` and `src/study_buddy/config.py`): provider and
model, retry policy, quality-gate thresholds, chunking, embedding model, database URL, API key, rate limit.

## Deployment (CI/CD)

GitHub Actions validates every change. Merges to `main` are built by Jenkins, pushed to Docker Hub with an
immutable `vN` tag, committed back into `manifests/deployment.yaml`, and reconciled to Kubernetes by ArgoCD.

<img src="jenkins_pipeline.png" alt="Jenkins pipeline" width="100%">
<img src="argocd_dashboard.png" alt="ArgoCD" width="100%">

Demo video: https://www.youtube.com/watch?v=ukjcY50lZ7E

## Project layout

```
src/study_buddy/
  api/            FastAPI app, schemas, middleware (request id, rate limit, metrics)
  services.py     Application service: orchestrates retrieval, generation, grading, SM-2
  generation/     Prompts, structured schemas, quality gates, grading, generator
  rag/            Ingestion, chunking, BM25 + dense hybrid retrieval
  llm/            Provider protocol, Groq, deterministic fake, retry/metrics wrapper
  learning/       SM-2 spaced repetition
  persistence/    SQLAlchemy repository
  observability/  JSON logging, Prometheus metrics
  evals/          Eval runner and CLI
  ui/             Streamlit client (talks to the API only)
tests/            unit + integration (API contract, auth, rate limit, RAG flow)
evals/datasets/   Golden corpus and cases
```

## Known limitations / roadmap

- SQLite is the default store; use Postgres (`DATABASE_URL`) for multi-replica deployments. Retrieval
  indexes are rebuilt in memory per process; a vector DB (pgvector/Qdrant) is the next step at scale.
- No user accounts yet: progress is global. OAuth and per-user history are the natural next feature.
- Grounding check is lexical; an NLI/LLM verifier would catch paraphrased hallucinations.
- Scanned PDFs need OCR before ingestion.
