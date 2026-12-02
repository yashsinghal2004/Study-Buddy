"""Deterministic quality gates applied to every generated question."""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "and",
        "or",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "with",
        "as",
        "by",
        "from",
        "which",
        "what",
        "who",
        "whom",
        "how",
        "why",
        "when",
        "where",
        "do",
        "does",
        "did",
        "not",
        "no",
        "can",
        "could",
        "would",
        "should",
        "will",
        "shall",
        "may",
        "might",
        "must",
        "than",
        "then",
        "so",
        "such",
        "into",
        "about",
        "over",
        "under",
        "between",
    ]
)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def content_tokens(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in STOPWORDS}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def is_duplicate(candidate: str, accepted: list[str], threshold: float) -> bool:
    cand = content_tokens(candidate)
    return any(jaccard(cand, content_tokens(other)) >= threshold for other in accepted)


def grounding_overlap(answer: str, context: str) -> float:
    """Fraction of the answer's content tokens that occur in the context (1.0 = fully present)."""
    answer_tokens = content_tokens(answer) or set(tokenize(answer))
    if not answer_tokens:
        return 0.0
    context_tokens = set(tokenize(context))
    return len(answer_tokens & context_tokens) / len(answer_tokens)
