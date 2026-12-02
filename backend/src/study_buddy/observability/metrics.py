"""Prometheus metrics. One module so names/labels stay consistent."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "studybuddy_http_requests_total", "HTTP requests", ["method", "route", "status"]
)
HTTP_LATENCY = Histogram(
    "studybuddy_http_request_seconds",
    "HTTP request latency",
    ["method", "route"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
LLM_CALLS = Counter("studybuddy_llm_calls_total", "LLM calls", ["model", "outcome"])
LLM_LATENCY = Histogram(
    "studybuddy_llm_call_seconds",
    "LLM call latency",
    ["model"],
    buckets=(0.25, 0.5, 1, 2, 4, 8, 16, 32),
)
LLM_TOKENS = Counter("studybuddy_llm_tokens_total", "LLM tokens", ["model", "direction"])
QUESTIONS = Counter(
    "studybuddy_questions_total", "Generated question outcomes", ["outcome"]
)  # accepted | invalid | duplicate | ungrounded
GUARDRAIL_EVENTS = Counter(
    "studybuddy_guardrail_events_total", "Guardrail interventions", ["stage", "action"]
)  # stage: topic | context | output
RETRIEVAL_LATENCY = Histogram(
    "studybuddy_retrieval_seconds",
    "Retrieval latency (fusion + optional rerank)",
    ["reranked"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
AUTH_EVENTS = Counter("studybuddy_auth_events_total", "Auth events", ["event"])
