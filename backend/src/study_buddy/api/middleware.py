"""Cross-cutting HTTP concerns: request ids, rate limiting, metrics and access logs."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from study_buddy.api.errors import error_response
from study_buddy.api.ratelimit import InMemoryRateLimiter, RateLimiter, build_rate_limiter
from study_buddy.config import Settings
from study_buddy.observability import metrics
from study_buddy.observability.logging import request_id_var

log = logging.getLogger("study_buddy.api")
OPEN_PATHS = {"/health/live", "/health/ready", "/metrics", "/docs", "/openapi.json", "/redoc"}
AUTH_LIMIT_PER_MINUTE = 10  # credential endpoints get a much tighter budget than the API


def install_middleware(app: FastAPI, settings: Settings) -> None:
    limiter: RateLimiter = build_rate_limiter(settings.redis_url, settings.rate_limit_per_minute)
    auth_limiter: RateLimiter = (
        build_rate_limiter(settings.redis_url, AUTH_LIMIT_PER_MINUTE)
        if settings.redis_url
        else InMemoryRateLimiter(AUTH_LIMIT_PER_MINUTE)
    )

    @app.middleware("http")
    async def observe(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            path = request.url.path
            if path not in OPEN_PATHS:
                client = request.client.host if request.client else "unknown"
                is_auth = path.startswith("/v1/auth/")
                allowed = await (auth_limiter if is_auth else limiter).allow(
                    f"auth:{client}" if is_auth else client
                )
                if not allowed:
                    return error_response("rate_limited", "Too many requests.", 429, rid)
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        elapsed = time.perf_counter() - start
        route = getattr(request.scope.get("route"), "path", "unmatched")
        metrics.HTTP_REQUESTS.labels(request.method, route, response.status_code).inc()
        metrics.HTTP_LATENCY.labels(request.method, route).observe(elapsed)
        response.headers["x-request-id"] = rid
        log.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round(elapsed * 1000, 1),
                "request_id": rid,
            },
        )
        return response
