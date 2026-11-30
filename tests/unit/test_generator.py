from __future__ import annotations

import pytest
from pydantic import BaseModel

from study_buddy.config import Settings
from study_buddy.domain.models import Difficulty, QuestionType
from study_buddy.exceptions import GenerationError, LLMError
from study_buddy.generation.schemas import FillBlankBatch, FillBlankDraft, MCQBatch, MCQDraft
from study_buddy.generation.service import QuestionGenerator
from study_buddy.llm.base import LLMResult, Usage
from study_buddy.llm.fake import FakeLLM
from study_buddy.llm.resilient import ResilientLLM


class ScriptedLLM:
    """Returns pre-baked batches in order; lets tests inject bad/duplicate output."""

    model = "scripted"

    def __init__(self, *responses: BaseModel | Exception) -> None:
        self._responses = list(responses)
        self.calls = 0

    async def generate_structured(self, *, system: str, user: str, schema: type) -> LLMResult:  # type: ignore[type-arg]
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return LLMResult(parsed=item, usage=Usage(10, 5), latency_s=0.1, model=self.model)


def _mcq(q: str, opts: list[str] | None = None, idx: int = 0) -> MCQDraft:
    return MCQDraft(question=q, options=opts or ["a1", "b2", "c3", "d4"], correct_index=idx)


async def test_invalid_and_duplicate_drafts_are_filtered(settings: Settings) -> None:
    batch = MCQBatch(
        questions=[
            _mcq("Which planet is closest to the sun?"),
            _mcq("Which planet is the closest to the sun?"),  # duplicate
            _mcq("Broken question with repeated options", ["x", "x", "y", "z"]),  # invalid
            _mcq("What gas do plants absorb during photosynthesis?"),
        ]
    )
    gen = QuestionGenerator(ScriptedLLM(batch), settings)
    out = await gen.generate(
        topic="science", difficulty=Difficulty.EASY, question_type=QuestionType.MCQ, count=2
    )
    assert len(out.questions) == 2
    assert (out.stats.rejected_duplicate, out.stats.rejected_invalid) == (1, 1)
    assert out.stats.input_tokens == 10 and out.stats.rounds == 1


async def test_tops_up_in_a_second_round(settings: Settings) -> None:
    first = MCQBatch(questions=[_mcq("Which planet is closest to the sun?")])
    second = MCQBatch(questions=[_mcq("What gas do plants absorb during photosynthesis?")])
    llm = ScriptedLLM(first, second)
    out = await QuestionGenerator(llm, settings).generate(
        topic="science", difficulty=Difficulty.EASY, question_type=QuestionType.MCQ, count=2
    )
    assert llm.calls == 2 and len(out.questions) == 2 and out.stats.rounds == 2


async def test_shortfall_returns_warning_and_total_failure_raises(settings: Settings) -> None:
    only_one = MCQBatch(questions=[_mcq("Which planet is closest to the sun?")])
    llm = ScriptedLLM(only_one, MCQBatch(questions=[]), MCQBatch(questions=[]))
    out = await QuestionGenerator(llm, settings).generate(
        topic="s", difficulty=Difficulty.EASY, question_type=QuestionType.MCQ, count=3
    )
    assert out.warnings and "1 of 3" in out.warnings[0]

    empty = ScriptedLLM(*[MCQBatch(questions=[]) for _ in range(3)])
    with pytest.raises(GenerationError):
        await QuestionGenerator(empty, settings).generate(
            topic="s", difficulty=Difficulty.EASY, question_type=QuestionType.MCQ, count=1
        )


async def test_ungrounded_answers_are_rejected_in_rag_mode(settings: Settings) -> None:
    context = "Chlorophyll absorbs sunlight in the chloroplast."
    batch = FillBlankBatch(
        questions=[
            FillBlankDraft(question="Light is absorbed by ___ in plants.", answer="chlorophyll"),
            FillBlankDraft(question="The capital of France is ___ for sure.", answer="Paris"),
        ]
    )
    out = await QuestionGenerator(ScriptedLLM(batch), settings).generate(
        topic="plants",
        difficulty=Difficulty.EASY,
        question_type=QuestionType.FILL_BLANK,
        count=1,
        context=context,
    )
    assert out.questions[0].correct_answer == "chlorophyll"

    ungrounded_only = FillBlankBatch(questions=batch.questions[1:])
    strict = QuestionGenerator(ScriptedLLM(*[ungrounded_only] * 3), settings)
    with pytest.raises(GenerationError):
        await strict.generate(
            topic="plants",
            difficulty=Difficulty.EASY,
            question_type=QuestionType.FILL_BLANK,
            count=1,
            context=context,
        )


async def test_resilient_llm_retries_then_succeeds() -> None:
    good = MCQBatch(questions=[_mcq("Which planet is closest to the sun?")])
    flaky = ScriptedLLM(LLMError("boom"), LLMError("boom"), good)
    llm = ResilientLLM(flaky, max_attempts=3, wait_s=0)
    result = await llm.generate_structured(system="s", user="u", schema=MCQBatch)
    assert flaky.calls == 3 and result.parsed is good


async def test_resilient_llm_gives_up() -> None:
    flaky = ScriptedLLM(LLMError("a"), LLMError("b"))
    with pytest.raises(LLMError):
        await ResilientLLM(flaky, max_attempts=2, wait_s=0).generate_structured(
            system="s", user="u", schema=MCQBatch
        )


async def test_fake_llm_end_to_end_with_context(settings: Settings) -> None:
    context = (
        "Mitochondria generate most of the cell's energy through oxidative phosphorylation. "
        "The inner membrane is folded into cristae which increase surface area greatly."
    )
    for qtype in QuestionType:
        out = await QuestionGenerator(FakeLLM(), settings).generate(
            topic="mito",
            difficulty=Difficulty.MEDIUM,
            question_type=qtype,
            count=2,
            context=context,
        )
        assert len(out.questions) == 2
