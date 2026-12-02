"""Question generation pipeline: prompt -> structured LLM call -> validate -> quality gates."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from pydantic import ValidationError

from study_buddy.config import Settings
from study_buddy.domain.models import (
    Difficulty,
    FillBlankQuestion,
    GenerationStats,
    MCQQuestion,
    Question,
    QuestionType,
)
from study_buddy.exceptions import GenerationError
from study_buddy.generation import guardrails, prompts, quality
from study_buddy.generation.schemas import (
    FillBlankBatch,
    FillBlankDraft,
    MCQBatch,
    MCQDraft,
)
from study_buddy.llm.base import LLMClient
from study_buddy.observability import metrics

log = logging.getLogger(__name__)

_OVERSHOOT = 2  # ask for a few extra so quality filtering rarely forces another round


@dataclass
class GenerationOutcome:
    questions: list[Question]
    stats: GenerationStats
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RoundStarted:
    round: int
    accepted: int
    requested: int


@dataclass(frozen=True)
class QuestionAccepted:
    question: Question


GenerationEvent = RoundStarted | QuestionAccepted | GenerationOutcome


class QuestionGenerator:
    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self._llm = llm
        self._s = settings

    async def generate(
        self,
        *,
        topic: str,
        difficulty: Difficulty,
        question_type: QuestionType,
        count: int,
        context: str | None = None,
    ) -> GenerationOutcome:
        outcome: GenerationOutcome | None = None
        async for event in self.generate_stream(
            topic=topic,
            difficulty=difficulty,
            question_type=question_type,
            count=count,
            context=context,
        ):
            if isinstance(event, GenerationOutcome):
                outcome = event
        assert outcome is not None  # generate_stream always ends with an outcome or raises
        return outcome

    async def generate_stream(
        self,
        *,
        topic: str,
        difficulty: Difficulty,
        question_type: QuestionType,
        count: int,
        context: str | None = None,
    ) -> AsyncIterator[GenerationEvent]:
        """Yield progress and each accepted question as soon as it passes the gates."""
        stats = GenerationStats(requested=count)
        accepted: list[Question] = []
        asked: list[str] = []

        for round_no in range(1, self._s.generation_max_rounds + 1):
            remaining = count - len(accepted)
            if remaining <= 0:
                break
            stats.rounds = round_no
            yield RoundStarted(round_no, len(accepted), count)
            drafts = await self._call_llm(
                topic=topic,
                difficulty=difficulty,
                question_type=question_type,
                count=remaining + _OVERSHOOT,
                context=context,
                already_asked=asked,
                stats=stats,
            )
            for draft in drafts:
                if len(accepted) >= count:
                    break
                question = self._promote(draft, stats)
                if question is None:
                    continue
                if self._s.guardrails_enabled and not guardrails.output_is_safe(
                    question.question, question.correct_answer, question.explanation
                ):
                    stats.rejected_unsafe += 1
                    metrics.QUESTIONS.labels("unsafe").inc()
                    metrics.GUARDRAIL_EVENTS.labels("output", "rejected").inc()
                    continue
                if quality.is_duplicate(question.question, asked, self._s.dedupe_threshold):
                    stats.rejected_duplicate += 1
                    metrics.QUESTIONS.labels("duplicate").inc()
                    continue
                if context and not self._is_grounded(question, context):
                    stats.rejected_ungrounded += 1
                    metrics.QUESTIONS.labels("ungrounded").inc()
                    continue
                accepted.append(question)
                asked.append(question.question)
                metrics.QUESTIONS.labels("accepted").inc()
                yield QuestionAccepted(question)

        stats.accepted = len(accepted)
        if not accepted:
            raise GenerationError(
                "No acceptable questions were produced "
                f"(invalid={stats.rejected_invalid}, duplicate={stats.rejected_duplicate}, "
                f"ungrounded={stats.rejected_ungrounded}, unsafe={stats.rejected_unsafe})."
            )
        warnings = []
        if len(accepted) < count:
            warnings.append(f"Only {len(accepted)} of {count} questions passed quality checks.")
        log.info("generation complete", extra=stats.model_dump())
        yield GenerationOutcome(accepted, stats, warnings)

    async def _call_llm(
        self,
        *,
        topic: str,
        difficulty: Difficulty,
        question_type: QuestionType,
        count: int,
        context: str | None,
        already_asked: list[str],
        stats: GenerationStats,
    ) -> list[MCQDraft | FillBlankDraft]:
        user = prompts.build_user_prompt(
            topic=topic,
            difficulty=difficulty,
            question_type=question_type,
            count=count,
            context=context,
            already_asked=already_asked or None,
        )
        if question_type is QuestionType.MCQ:
            mcq = await self._llm.generate_structured(
                system=prompts.SYSTEM_PROMPT, user=user, schema=MCQBatch
            )
            usage, latency = mcq.usage, mcq.latency_s
            drafts: list[MCQDraft | FillBlankDraft] = [*mcq.parsed.questions]
        else:
            fill = await self._llm.generate_structured(
                system=prompts.SYSTEM_PROMPT, user=user, schema=FillBlankBatch
            )
            usage, latency = fill.usage, fill.latency_s
            drafts = [*fill.parsed.questions]
        stats.input_tokens += usage.input_tokens
        stats.output_tokens += usage.output_tokens
        stats.llm_latency_s += latency
        return drafts

    @staticmethod
    def _promote(draft: MCQDraft | FillBlankDraft, stats: GenerationStats) -> Question | None:
        try:
            if isinstance(draft, MCQDraft):
                return MCQQuestion(**draft.model_dump())
            return FillBlankQuestion(**draft.model_dump())
        except ValidationError as exc:
            stats.rejected_invalid += 1
            metrics.QUESTIONS.labels("invalid").inc()
            log.debug("draft rejected", extra={"error": str(exc)})
            return None

    def _is_grounded(self, question: Question, context: str) -> bool:
        if self._s.grounding_min_overlap <= 0:
            return True
        overlap = quality.grounding_overlap(question.correct_answer, context)
        return overlap >= self._s.grounding_min_overlap
