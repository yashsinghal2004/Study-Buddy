# Architecture & design decisions

## Request flow: generate a grounded quiz

1. `POST /v1/quizzes` → middleware assigns a request id, applies the rate limit, starts metrics timers.
2. `StudyBuddyService.create_quiz` screens the topic for injection, retrieves the top-k chunks from the
   *caller's* document index (BM25 + dense fused with RRF, optionally reranked by a cross-encoder) and strips
   instruction-like lines from the retrieved text.
3. `QuestionGenerator` builds a versioned prompt, calls the LLM once for the whole batch (plus a small
   overshoot), and receives a schema-constrained `MCQBatch` / `FillBlankBatch`.
4. Each draft is promoted to a strict domain model. Drafts that fail validation, duplicate an accepted
   question (token Jaccard), or whose answer is not supported by the context are rejected and counted.
5. If fewer than N survive, another round asks for the remainder while listing questions already asked.
6. The quiz (with answers) is stored; the response contains only questions and options.
7. `POST .../grade` grades on the server, updates the user's FSRS state for the topic, and returns the next
   review date.

`POST /v1/quizzes/stream` runs the same pipeline but emits `round`, `question` and `done` Server-Sent Events as
questions clear the gates; topic and document errors are raised before the stream starts so they are real HTTP
statuses.

## Decisions (ADR summary)

**1. One batched call instead of N sequential calls.** The original app made one request per question.
Batching cuts latency and cost roughly N-fold and lets the model avoid duplicates within a batch.
Trade-off: a malformed response affects the whole batch, mitigated by lenient drafts + per-item validation.

**2. Lenient drafts, strict domain models.** Strict schemas passed to the model make providers reject
the whole response when one item is slightly off. Drafts accept anything; the domain layer enforces
invariants (4 unique options, valid index, blank marker) and reports exactly why items were rejected.

**3. Server-side grading and answer secrecy.** Returning correct answers to the browser lets any client
cheat and makes scores meaningless. Answers are stored server-side and only revealed after grading.

**4. Hybrid retrieval with RRF, dense optional.** BM25 is strong for keyword-rich study notes and has no
model dependency, so it is the default and runs in CI. Dense embeddings (`EMBEDDING_MODEL`, fastembed) are
fused via Reciprocal Rank Fusion, which needs no score calibration between the two rankers.

**5. Provider behind a protocol + deterministic fake.** `LLMClient` isolates vendor code in one file.
The fake provider makes the API, UI, CI and evals runnable with no key or network, and keeps tests fast.

**6. Retries own the metrics.** The SDK's built-in retries are disabled so each attempt is logged and
counted by `ResilientLLM`; hidden retries make latency and error-rate dashboards misleading.

**7. Evals as a CI gate.** Prompt, retrieval or validation changes can silently regress quality. Datasets
and thresholds live in the repo, reports record the prompt version, and CI fails the build on regression.

**8. The front end talks only to the API, and the API's only client is the front end's server.** The web app
has no business logic (see 17), so the same backend can serve another client, and the API can be load-tested
and secured independently.

**9. Per-user isolation lives in the repository, not only the API.** Every row carries `user_id` and every
repository method takes it, so a missed check in a route cannot leak data. The in-memory retriever cache is keyed
by `(user_id, document_id)` for the same reason. `AUTH_ENABLED=false` maps everyone to one `public` user.

**10. FSRS over SM-2.** SM-2 has one ease factor and ignores how late a review was. FSRS tracks stability and
difficulty and targets a retention (default 90%), so it schedules better from the same data. SM-2 stays available
(`SCHEDULER=sm2`) and shares the persisted state, so switching does not lose history.

**11. Two-stage retrieval.** Cheap fusion recalls candidates; an optional cross-encoder scores query and passage
together for the final order. It is opt-in (`RERANKER_MODEL`) because it adds a model download and latency;
`study-buddy-eval --reranker-model ...` measures the effect before you enable it.

**12. Guardrails are layered and measured.** Topic screening and context sanitising run before the model, an
output policy runs after, and the prompt itself still treats context as untrusted. All of it is heuristic, so an
eval with attacks and benign look-alikes reports block rate and false positives instead of assuming it works.

**13. Redis only where state must be shared.** The HPA runs several replicas, so an in-process rate limiter is
wrong (limits multiply by replica count). Redis holds only rate-limit counters and the limiter fails open if Redis
is down. LLM responses are deliberately *not* cached: varied questions are the product.

**14. OpenTelemetry instead of a vendor SDK.** Spans use the GenAI semantic conventions and export over OTLP, so
Langfuse, Phoenix, Tempo or Jaeger can consume them without code changes. Prompt and note text is never attached.

**15. MCP is a thin read-only adapter.** Quiz generation and grading stay in the app, where the quality gates,
answer secrecy and scheduling bookkeeping live; MCP exposes search and progress only, as one fixed user.

**16. Alembic owns the production schema.** `create_all` is for SQLite and tests. CI proves that `upgrade head`
matches the ORM models (no drift) and that `downgrade base` works, then smoke-tests the API on real Postgres.

**17. Next.js as a backend-for-frontend, not a second backend.** The browser talks only to the Next.js server.
Login exchanges credentials for the API token and stores it in an `httpOnly` cookie; `/api/*` is a streaming
proxy to the API's `/v1/*` that adds the bearer token. Consequences: XSS cannot read the token, there is no
CORS surface, the API needs no public ingress, and SSE and multipart uploads pass through unbuffered. The proxy
allows only `[A-Za-z0-9_-]` path segments, never forwards a browser-supplied `Authorization`, refuses
credential routes (they have their own cookie-setting handlers) and rejects mutating requests whose `Origin`
is not the site (CSRF defence in depth on top of `SameSite=Lax`). Server components do only the auth gate;
data screens use TanStack Query because they are per-user and not indexable.

**18. The OpenAPI file is the contract, and drift fails CI.** `backend/openapi.json` is generated from the app
and a backend test fails if it is stale; the frontend generates `schema.d.ts` from it and CI fails if that is
stale. Hand-written client types would drift silently.

**19. Monorepo with per-component CI and shared infrastructure.** `backend/` and `frontend/` build, test and
version independently (path-filtered workflows), while `deploy/` and the platform workflow cover what only makes
sense together: both images, the composed stack, Kubernetes, monitoring and secret scanning.

**20. Kustomize overlays instead of copied manifests.** `base` is what is common; `demo` is single-replica
SQLite (the old behaviour, so existing ArgoCD demos keep working); `production` adds Postgres, Redis, accounts, an
Argo `PreSync` migration Job and an HPA. CI renders both overlays so a broken patch cannot merge.

**21. Account deletion is a first-class feature.** `POST /v1/account/delete` re-authenticates with the password
and erases documents, chunks, quizzes, attempts, schedules and the user in one transaction, then drops cached
retrievers. It is a `POST` because `DELETE` request bodies are dropped by many proxies.

## Operational notes

- **Metrics:** `studybuddy_http_*`, `studybuddy_llm_*` (calls, latency, tokens), `studybuddy_questions_total{outcome}`,
  `studybuddy_guardrail_events_total`, `studybuddy_retrieval_seconds`, `studybuddy_auth_events_total`.
- **Alerts and dashboards:** `deploy/monitoring/prometheus/alerts.yml` (SLO burn rate, LLM failures, quality drop, abuse spikes),
  `deploy/monitoring/grafana/dashboards/study-buddy.json`.
- **Traces:** set `OTEL_ENDPOINT`; spans `quiz.create`, `retrieval.search`, `llm.generate_structured`, `documents.ingest`.
- **Logs:** JSON in containers (`LOG_JSON=true`), each line carries `request_id`.
- **Scaling:** with Postgres (`DATABASE_URL`) and Redis (`REDIS_URL`) the API is stateless apart from the
  per-process retriever cache, so replicas can scale horizontally.
- **Security posture:** non-root image, dropped capabilities, no secrets in the image (`.dockerignore`),
  secrets via Kubernetes Secret, gitleaks + pip-audit + Trivy in CI.
