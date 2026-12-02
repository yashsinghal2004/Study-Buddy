"""Hybrid retrieval: BM25 (lexical) + optional dense embeddings, fused with RRF."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Protocol

from study_buddy.domain.models import Chunk
from study_buddy.generation.quality import STOPWORDS, tokenize

_RRF_K = 60


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class Reranker(Protocol):
    """Scores (query, passage) pairs jointly, e.g. a cross-encoder. Higher is more relevant."""

    def score(self, query: str, passages: list[str]) -> list[float]: ...


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float


def _terms(text: str) -> list[str]:
    return [t for t in tokenize(text) if t not in STOPWORDS]


class BM25Index:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self._docs = [Counter(d) for d in documents]
        self._lengths = [len(d) for d in documents]
        self._avg = (sum(self._lengths) / len(documents)) if documents else 0.0
        self._k1, self._b = k1, b
        df: Counter[str] = Counter()
        for d in self._docs:
            df.update(d.keys())
        n = len(documents)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query_terms: list[str]) -> list[float]:
        out = []
        for tf, length in zip(self._docs, self._lengths, strict=True):
            score = 0.0
            for term in query_terms:
                f = tf.get(term, 0)
                if f:
                    denom = f + self._k1 * (1 - self._b + self._b * length / (self._avg or 1))
                    score += self._idf[term] * f * (self._k1 + 1) / denom
            out.append(score)
        return out


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class HybridRetriever:
    def __init__(
        self,
        chunks: list[Chunk],
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        rerank_candidates: int = 20,
    ) -> None:
        self._chunks = chunks
        self._reranker = reranker
        self._rerank_candidates = rerank_candidates
        self._bm25 = BM25Index([_terms(c.text) for c in chunks])
        self._embedder = embedder
        self._vectors = embedder.embed([c.text for c in chunks]) if embedder and chunks else []

    @property
    def chunks(self) -> list[Chunk]:
        return self._chunks

    def search(self, query: str, k: int = 5) -> list[ScoredChunk]:
        if not self._chunks:
            return []
        lexical = self._bm25.scores(_terms(query))
        rankings: list[list[int]] = []
        if any(s > 0 for s in lexical):
            rankings.append(sorted(range(len(lexical)), key=lambda i: -lexical[i]))
        if self._embedder is not None:
            qv = self._embedder.embed([query])[0]
            dense = [_cosine(qv, v) for v in self._vectors]
            rankings.append(sorted(range(len(dense)), key=lambda i: -dense[i]))
        if not rankings:  # no signal at all: fall back to document order
            return [ScoredChunk(c, 0.0) for c in self._chunks[:k]]

        fused: dict[int, float] = {}
        for ranking in rankings:
            for rank, idx in enumerate(ranking):
                fused[idx] = fused.get(idx, 0.0) + 1.0 / (_RRF_K + rank + 1)
        if self._reranker is None:
            best = sorted(fused, key=lambda i: -fused[i])[:k]
            return [ScoredChunk(self._chunks[i], fused[i]) for i in best]

        # Two-stage retrieval: cheap fusion recalls candidates, the cross-encoder orders them.
        candidates = sorted(fused, key=lambda i: -fused[i])[: max(k, self._rerank_candidates)]
        scores = self._reranker.score(query, [self._chunks[i].text for i in candidates])
        ranked = sorted(zip(candidates, scores, strict=True), key=lambda p: -p[1])[:k]
        return [ScoredChunk(self._chunks[i], float(sc)) for i, sc in ranked]
