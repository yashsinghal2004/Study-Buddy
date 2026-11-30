# Architecture & design decisions

## Request flow: generate a grounded quiz

1. `POST /v1/quizzes` → middleware assigns a request id, applies the rate limit, starts metrics timers.
2. `StudyBuddyService.create_quiz` retrieves the top-k chunks for the topic from the document's hybrid index.
3. `QuestionGenerator` builds a versioned prompt, calls the LLM once for the whole batch (plus a small
   overshoot), and receives a schema-constrained `MCQBatch` / `FillBlankBatch`.
4. Each draft is promoted to a strict domain model. Drafts that fail validation, duplicate an accepted
   question (token Jaccard), or whose answer is not supported by the context are rejected and counted.
5. If fewer than N survive, another round asks for the remainder while listing questions already asked.
6. The quiz (with answers) is stored; the response contains only questions and options.
7. `POST .../grade` grades on the server, updates the topic's SM-2 state, and returns the next review date.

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

**8. Streamlit talks only to the API.** The UI has no business logic, so the same backend can serve a
different front end, and the API can be load-tested and secured independently.

## Operational notes

- **Metrics:** `studybuddy_http_*`, `studybuddy_llm_*` (calls, latency, tokens), `studybuddy_questions_total{outcome}`.
- **Logs:** JSON in containers (`LOG_JSON=true`), each line carries `request_id`.
- **Scaling:** the API is stateless except SQLite and the in-process retriever cache. For multiple
  replicas use Postgres and a shared vector store.
- **Security posture:** non-root image, dropped capabilities, no secrets in the image (`.dockerignore`),
  secrets via Kubernetes Secret, gitleaks + pip-audit + Trivy in CI.
