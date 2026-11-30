"""Application service layer: orchestrates generation, retrieval, persistence and grading."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, Field

from study_buddy.config import Settings
from study_buddy.domain.models import (
    Difficulty,
    GenerationStats,
    GradeResult,
    QuestionType,
    Quiz,
)
from study_buddy.exceptions import NotFoundError, PayloadTooLargeError
from study_buddy.generation.grading import grade_quiz
from study_buddy.generation.service import QuestionGenerator
from study_buddy.learning import sm2
from study_buddy.llm.base import LLMClient
from study_buddy.persistence.repository import DocumentInfo, Repository, TopicProgress
from study_buddy.rag.ingest import build_chunks
from study_buddy.rag.retrieval import Embedder, HybridRetriever


class QuizRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    question_type: QuestionType = QuestionType.MCQ
    difficulty: Difficulty = Difficulty.MEDIUM
    num_questions: int = Field(5, ge=1, le=10)
    document_id: str | None = None


class QuizOutcome(BaseModel):
    quiz: Quiz
    stats: GenerationStats
    warnings: list[str] = []


class StudyBuddyService:
    def __init__(
        self,
        *,
        settings: Settings,
        llm: LLMClient,
        repo: Repository,
        embedder: Embedder | None = None,
    ) -> None:
        self._s = settings
        self._repo = repo
        self._embedder = embedder
        self._generator = QuestionGenerator(llm, settings)
        self._retrievers: dict[str, HybridRetriever] = {}

    # -- documents ----------------------------------------------------------------------------
    async def ingest_document(self, filename: str, data: bytes) -> DocumentInfo:
        if len(data) > self._s.max_upload_mb * 1024 * 1024:
            raise PayloadTooLargeError(f"File exceeds {self._s.max_upload_mb} MB limit.")
        doc_id = uuid4().hex[:12]
        chunks = await asyncio.to_thread(
            build_chunks,
            doc_id,
            filename,
            data,
            size=self._s.chunk_size,
            overlap=self._s.chunk_overlap,
        )
        await asyncio.to_thread(self._repo.add_document, doc_id, filename, chunks)
        return DocumentInfo(
            id=doc_id, filename=filename, chunks=len(chunks), created_at=datetime.now(UTC)
        )

    async def list_documents(self) -> list[DocumentInfo]:
        return await asyncio.to_thread(self._repo.list_documents)

    async def _retriever(self, document_id: str) -> HybridRetriever:
        if document_id not in self._retrievers:
            chunks = await asyncio.to_thread(self._repo.get_chunks, document_id)
            if not chunks:
                raise NotFoundError(f"Document {document_id!r} not found.")
            self._retrievers[document_id] = await asyncio.to_thread(
                HybridRetriever, chunks, self._embedder
            )
        return self._retrievers[document_id]

    # -- quizzes ------------------------------------------------------------------------------
    async def create_quiz(self, req: QuizRequest) -> QuizOutcome:
        context: str | None = None
        if req.document_id:
            retriever = await self._retriever(req.document_id)
            hits = retriever.search(req.topic, k=self._s.retrieval_top_k)
            context = "\n\n".join(h.chunk.text for h in hits)

        outcome = await self._generator.generate(
            topic=req.topic,
            difficulty=req.difficulty,
            question_type=req.question_type,
            count=min(req.num_questions, self._s.max_questions),
            context=context,
        )
        quiz = Quiz(
            topic=req.topic.strip(),
            difficulty=req.difficulty,
            question_type=req.question_type,
            document_id=req.document_id,
            questions=outcome.questions,
        )
        await asyncio.to_thread(self._repo.save_quiz, quiz)
        return QuizOutcome(quiz=quiz, stats=outcome.stats, warnings=outcome.warnings)

    async def get_quiz(self, quiz_id: str) -> Quiz:
        quiz = await asyncio.to_thread(self._repo.get_quiz, quiz_id)
        if quiz is None:
            raise NotFoundError(f"Quiz {quiz_id!r} not found.")
        return quiz

    async def grade(self, quiz_id: str, answers: dict[str, str]) -> GradeResult:
        quiz = await self.get_quiz(quiz_id)
        result = grade_quiz(quiz, answers)

        topic_key = quiz.topic.casefold()
        state, _, _ = await asyncio.to_thread(self._repo.get_review_state, topic_key)
        new_state = sm2.update(state, sm2.quality_from_percentage(result.percentage))
        now = datetime.now(UTC)
        next_at = sm2.next_review(new_state, now)
        await asyncio.to_thread(
            lambda: self._repo.record_attempt(
                quiz_id=quiz.id,
                topic=topic_key,
                correct=result.correct,
                total=result.total,
                percentage=result.percentage,
                state=new_state,
                next_review_at=next_at,
            )
        )
        result.next_review_at = next_at
        return result

    async def progress(self) -> list[TopicProgress]:
        return await asyncio.to_thread(self._repo.list_progress, datetime.now(UTC))
