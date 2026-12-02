"""Core domain models. Validation lives here so every layer shares the same invariants."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator

BLANK = "___"
_BLANK_RE = re.compile(r"_{2,}")


def _new_id() -> str:
    return uuid4().hex[:12]


def _now() -> datetime:
    return datetime.now(UTC)


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class QuestionType(StrEnum):
    MCQ = "mcq"
    FILL_BLANK = "fill_blank"


class MCQQuestion(BaseModel):
    type: Literal["mcq"] = "mcq"
    id: str = Field(default_factory=_new_id)
    question: str = Field(min_length=8)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str = ""

    @field_validator("question", "explanation")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("options")
    @classmethod
    def _options_unique(cls, v: list[str]) -> list[str]:
        cleaned = [o.strip() for o in v]
        if any(not o for o in cleaned):
            raise ValueError("options must be non-empty")
        if len({o.casefold() for o in cleaned}) != len(cleaned):
            raise ValueError("options must be unique")
        return cleaned

    @property
    def correct_answer(self) -> str:
        return self.options[self.correct_index]


class FillBlankQuestion(BaseModel):
    type: Literal["fill_blank"] = "fill_blank"
    id: str = Field(default_factory=_new_id)
    question: str = Field(min_length=8)
    answer: str = Field(min_length=1)
    accepted_answers: list[str] = Field(default_factory=list)
    explanation: str = ""

    @field_validator("question")
    @classmethod
    def _normalise_blank(cls, v: str) -> str:
        v = _BLANK_RE.sub(BLANK, v.strip())
        if BLANK not in v:
            raise ValueError(f"fill-in-the-blank question must contain {BLANK!r}")
        return v

    @field_validator("answer", "explanation")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @property
    def correct_answer(self) -> str:
        return self.answer


Question = Annotated[MCQQuestion | FillBlankQuestion, Field(discriminator="type")]


class Quiz(BaseModel):
    id: str = Field(default_factory=_new_id)
    topic: str
    difficulty: Difficulty
    question_type: QuestionType
    document_id: str | None = None
    questions: list[Question]
    created_at: datetime = Field(default_factory=_now)


class Chunk(BaseModel):
    id: str = Field(default_factory=_new_id)
    document_id: str
    index: int
    page: int | None = None
    text: str


class GenerationStats(BaseModel):
    requested: int
    accepted: int = 0
    rejected_invalid: int = 0
    rejected_duplicate: int = 0
    rejected_ungrounded: int = 0
    rejected_unsafe: int = 0
    rounds: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    llm_latency_s: float = 0.0

    @model_validator(mode="after")
    def _non_negative(self) -> GenerationStats:
        if self.accepted < 0:
            raise ValueError("accepted must be >= 0")
        return self


class QuestionResult(BaseModel):
    question_id: str
    question: str
    user_answer: str | None
    correct_answer: str
    is_correct: bool
    explanation: str = ""


class GradeResult(BaseModel):
    quiz_id: str
    topic: str
    correct: int
    total: int
    percentage: float
    results: list[QuestionResult]
    next_review_at: datetime | None = None
