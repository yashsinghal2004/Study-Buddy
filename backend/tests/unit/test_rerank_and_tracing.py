import pytest

from study_buddy.domain.models import Chunk
from study_buddy.observability import tracing
from study_buddy.rag.retrieval import HybridRetriever


class ShortestFirstReranker:
    """Stub cross-encoder: on-topic first, then longest (the opposite of BM25 length bias)."""

    def __init__(self) -> None:
        self.calls: list[int] = []

    def score(self, query: str, passages: list[str]) -> list[float]:
        self.calls.append(len(passages))
        return [(1000.0 if query in p else 0.0) + len(p) for p in passages]


def _chunks() -> list[Chunk]:
    texts = [
        "photosynthesis converts light energy " + "padding " * 20,
        "photosynthesis happens in chloroplasts",
        "the calvin cycle is part of photosynthesis " + "padding " * 8,
        "unrelated text about volcanoes",
    ]
    return [Chunk(document_id="d", index=i, text=t) for i, t in enumerate(texts)]


def test_reranker_reorders_fused_candidates() -> None:
    plain = HybridRetriever(_chunks()).search("photosynthesis", k=3)
    rr = ShortestFirstReranker()
    reranked = HybridRetriever(_chunks(), reranker=rr, rerank_candidates=10).search(
        "photosynthesis", k=3
    )
    assert reranked[0].chunk.index == 0 and plain[0].chunk.index == 1
    assert [h.chunk.index for h in reranked] != [h.chunk.index for h in plain]
    assert rr.calls and rr.calls[0] >= 3  # candidates were over-fetched for the second stage


def test_reranker_not_used_without_chunks() -> None:
    rr = ShortestFirstReranker()
    assert HybridRetriever([], reranker=rr).search("x") == []
    assert rr.calls == []


def test_spans_are_recorded_with_genai_attributes() -> None:
    pytest.importorskip("opentelemetry.sdk")
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)  # the first provider set in a process wins

    with (
        tracing.span("outer", k=1),
        tracing.span("inner", **{"gen_ai.request.model": "m", "skipped": None}) as sp,
    ):
        sp.set_attribute("gen_ai.usage.input_tokens", 7)
        assert tracing.current_trace_id()

    spans = {s.name: s for s in exporter.get_finished_spans()}
    if not spans:
        pytest.skip("a different global tracer provider was installed earlier in this process")
    inner, outer = spans["inner"], spans["outer"]
    assert inner.attributes["gen_ai.usage.input_tokens"] == 7
    assert "skipped" not in inner.attributes
    assert inner.parent.span_id == outer.context.span_id


def test_setup_tracing_disabled_without_endpoint() -> None:
    assert tracing.setup_tracing(None, "svc") is False
