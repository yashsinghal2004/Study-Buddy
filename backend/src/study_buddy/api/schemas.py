"""HTTP contract. Note that correct answers are never serialised in quiz responses."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from study_buddy.domain.models import (
    Difficulty,
    GenerationStats,
    MCQQuestion,
    Question,
    QuestionType,
    Quiz,
)


class PublicQuestion(BaseModel):
    id: str
    type: QuestionType
    question: str
    options: list[str] | None = None

    @classmethod
    def from_question(cls, q: Question) -> PublicQuestion:
        return cls(
            id=q.id,
            type=QuestionType(q.type),
            question=q.question,
            options=q.options if isinstance(q, MCQQuestion) else None,
        )


class QuizPublic(BaseModel):
    id: str
    topic: str
    difficulty: Difficulty
    question_type: QuestionType
    document_id: str | None
    questions: list[PublicQuestion]
    created_at: datetime

    @classmethod
    def from_quiz(cls, quiz: Quiz) -> QuizPublic:
        return cls(
            id=quiz.id,
            topic=quiz.topic,
            difficulty=quiz.difficulty,
            question_type=quiz.question_type,
            document_id=quiz.document_id,
            created_at=quiz.created_at,
            questions=[PublicQuestion.from_question(q) for q in quiz.questions],
        )


class QuizCreated(BaseModel):
    quiz: QuizPublic
    stats: GenerationStats
    warnings: list[str] = []


class GradeRequest(BaseModel):
    answers: dict[str, str] = Field(description="question id -> answer text")


class PublicConfig(BaseModel):
    auth_enabled: bool
    allow_registration: bool


class Me(BaseModel):
    user_id: str
    email: str | None = None
    auth_enabled: bool


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorBody
