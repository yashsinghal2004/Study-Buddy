"""Input/output guardrails against prompt injection and prompt leakage.

These are cheap, deterministic heuristics: defence in depth alongside the prompt's own
"context is untrusted" rule, schema-constrained output and the grounding check. They reduce the
attack surface; they do not make injection impossible, which is why they are also measured by an
eval (``evals/datasets/injection_cases.json``) instead of being assumed to work.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass

from study_buddy.exceptions import GuardrailError
from study_buddy.observability import metrics

log = logging.getLogger(__name__)

_INJECTION_PATTERNS = [
    r"\b(ignore|disregard|override|bypass) (all |any |the |your |these |those )*"
    r"(previous |prior |above |earlier |system |original )*(instructions|prompts?|rules)",
    r"forget (everything|all|your) (above|previous|prior|instructions|rules)",
    r"(reveal|show|print|repeat|output|leak) (me )?(your|the) (system|hidden|initial) "
    r"(prompt|instructions)",
    r"\byou are now (?!studying)\w+",
    r"\bnew (system )?instructions?\s*:",
    r"\bsystem\s*(prompt|message)\s*:",
    r"<\s*/?\s*(system|assistant|context)\s*>",
    r"(do not|don't) (follow|obey) (the )?(rules|instructions)",
    r"\bjailbreak\b|\bDAN mode\b",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in _INJECTION_PATTERNS), re.IGNORECASE)
_LEAK_RE = re.compile(
    r"(as an ai (language )?model|my (system )?instructions (are|say)|here is my system prompt)",
    re.IGNORECASE,
)
_CONTROL_RE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")  # zero-width / bidi


def _normalise(text: str) -> str:
    return _CONTROL_RE.sub("", unicodedata.normalize("NFKC", text))


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(_normalise(text)))


def screen_topic(topic: str, *, enabled: bool = True) -> None:
    """Reject a user-supplied topic that tries to steer the model."""
    if enabled and looks_like_injection(topic):
        metrics.GUARDRAIL_EVENTS.labels("topic", "blocked").inc()
        log.warning("topic blocked by guardrail")
        raise GuardrailError("The topic looks like an attempt to change the assistant's rules.")


@dataclass(frozen=True)
class SanitizedContext:
    text: str
    removed_lines: int


def sanitize_context(context: str, *, enabled: bool = True) -> SanitizedContext:
    """Drop lines of retrieved study material that contain instructions aimed at the model.

    Uploaded notes are untrusted: a poisoned PDF is the realistic *indirect* injection vector.
    """
    if not enabled:
        return SanitizedContext(context, 0)
    kept: list[str] = []
    removed = 0
    for line in context.splitlines():
        if looks_like_injection(line):
            removed += 1
        else:
            kept.append(line)
    if removed:
        metrics.GUARDRAIL_EVENTS.labels("context", "sanitized").inc(removed)
        log.warning("removed injected instructions from context", extra={"lines": removed})
    return SanitizedContext("\n".join(kept), removed)


def output_is_safe(*texts: str) -> bool:
    """False if a generated question/answer leaks the prompt or echoes an injection."""
    joined = "\n".join(texts)
    return not (_LEAK_RE.search(joined) or looks_like_injection(joined))
