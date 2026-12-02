"""Deterministic offline provider.

Builds cloze-style questions straight from the supplied <context> (or generic templates without
one). It lets the whole pipeline (API, UI, CI, evals) run with no API key and no network.
It is a test double for the *pipeline*; it says nothing about real model quality.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

from study_buddy.generation.quality import STOPWORDS
from study_buddy.generation.schemas import (
    FillBlankBatch,
    FillBlankDraft,
    JudgeVerdict,
    MCQBatch,
    MCQDraft,
)
from study_buddy.llm.base import LLMResult, Usage

_FACETS = (
    "definition", "origin", "purpose", "limitation", "example", "mechanism",
    "benefit", "risk", "history", "application", "component", "measurement",
)  # fmt: skip
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-]{4,}")


def _field(prompt: str, name: str, default: str = "") -> str:
    m = re.search(rf"^{name}: (.*)$", prompt, re.MULTILINE)
    return m.group(1).strip() if m else default


def _context(prompt: str) -> str | None:
    m = re.search(r"<context>\n(.*?)\n</context>", prompt, re.DOTALL)
    return m.group(1) if m else None


def _keywords(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for w in _WORD_RE.findall(text):
        if w.lower() not in STOPWORDS:
            seen.setdefault(w, None)
    return list(seen)


class FakeLLM:
    model = "fake-deterministic"

    async def generate_structured[S: BaseModel](
        self, *, system: str, user: str, schema: type[S]
    ) -> LLMResult[S]:
        parsed: Any
        if schema is JudgeVerdict:
            parsed = JudgeVerdict(
                correctness=5, clarity=5, difficulty_fit=5, faithfulness=5, rationale="fake"
            )
        else:
            count = int(_field(user, "Number of questions", "1"))
            topic = _field(user, "Topic", "general knowledge")
            context = _context(user)
            if schema is MCQBatch:
                parsed = MCQBatch(questions=self._mcq(topic, count, context))
            elif schema is FillBlankBatch:
                parsed = FillBlankBatch(questions=self._fill(topic, count, context))
            else:  # pragma: no cover
                raise NotImplementedError(schema)
        usage = Usage(input_tokens=len(system + user) // 4, output_tokens=60)
        return LLMResult(parsed=parsed, usage=usage, latency_s=0.0, model=self.model)

    @staticmethod
    def _cloze(context: str, i: int) -> tuple[str, str, list[str]]:
        sentences = [s for s in _SENTENCE_RE.split(context) if len(s.split()) >= 6]
        sentence = sentences[i % len(sentences)] if sentences else context
        words = _keywords(sentence) or ["answer"]
        answer = max(words, key=len)
        blanked = re.sub(re.escape(answer), "___", sentence, count=1, flags=re.IGNORECASE)
        pool = [w for w in _keywords(context) if w.lower() != answer.lower()]
        return blanked, answer, pool

    def _fill(self, topic: str, count: int, context: str | None) -> list[FillBlankDraft]:
        out: list[FillBlankDraft] = []
        for i in range(count):
            if context:
                blanked, answer, _ = self._cloze(context, i)
                out.append(
                    FillBlankDraft(question=blanked, answer=answer, explanation="From text.")
                )
            else:
                facet = _FACETS[i % len(_FACETS)]
                out.append(
                    FillBlankDraft(
                        question=f"The {facet} of {topic} is best described as ___ (item {i}).",
                        answer=facet,
                        explanation="Generic fake question.",
                    )
                )
        return out

    def _mcq(self, topic: str, count: int, context: str | None) -> list[MCQDraft]:
        out: list[MCQDraft] = []
        for i in range(count):
            correct_pos = i % 4
            if context:
                blanked, answer, pool = self._cloze(context, i)
                distractors = [w for w in pool if w.lower() != answer.lower()][:3]
                while len(distractors) < 3:
                    distractors.append(f"unrelated{len(distractors)}")
                question = f"Which term correctly fills the blank? {blanked}"
            else:
                facet = _FACETS[i % len(_FACETS)]
                answer = f"{facet} claim"
                distractors = [f"{facet} myth {k}" for k in range(3)]
                question = f"What is a key idea about the {facet} of {topic}?"
            options = distractors[:]
            options.insert(correct_pos, answer)
            out.append(
                MCQDraft(
                    question=question,
                    options=options,
                    correct_index=correct_pos,
                    explanation="Generic fake explanation.",
                )
            )
        return out
