"""OpenTelemetry tracing that degrades to a no-op when the SDK is not installed.

Spans follow the OpenTelemetry GenAI semantic conventions (``gen_ai.*``) so any OTLP backend
(Jaeger, Tempo, Grafana, Langfuse, Phoenix) shows tokens and latency per request.
Prompt and completion *content* is deliberately never attached: study notes are private.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

log = logging.getLogger(__name__)

_trace: Any
try:  # the API package is tiny; without it every span is a no-op
    from opentelemetry import trace as _trace
except ImportError:  # pragma: no cover - only without the otel extra
    _trace = None


class _NoopSpan:
    def set_attribute(self, *_: Any, **__: Any) -> None:
        return None


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Any]:
    """Start a span; yields an object with ``set_attribute`` (a no-op stub when disabled).

    The tracer is looked up per call so a provider installed by ``setup_tracing`` (or by tests)
    is always honoured.
    """
    if _trace is None:
        yield _NoopSpan()
        return
    with _trace.get_tracer("study_buddy").start_as_current_span(name) as sp:
        for key, value in attributes.items():
            if value is not None:
                sp.set_attribute(key, value)
        yield sp


def current_trace_id() -> str | None:
    if _trace is None:
        return None
    ctx = _trace.get_current_span().get_span_context()
    return f"{ctx.trace_id:032x}" if ctx.is_valid else None


def setup_tracing(endpoint: str | None, service_name: str, app: Any | None = None) -> bool:
    """Install an OTLP/HTTP exporter and instrument FastAPI. Returns True when enabled."""
    if not endpoint:
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        log.warning("OTEL_ENDPOINT is set but the otel extra is missing: pip install '.[otel]'")
        return False

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    if app is not None:
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

            FastAPIInstrumentor.instrument_app(app, excluded_urls="health/.*,metrics")
        except ImportError:
            log.warning("opentelemetry-instrumentation-fastapi missing; HTTP spans disabled")
    log.info("tracing enabled", extra={"endpoint": endpoint})
    return True
