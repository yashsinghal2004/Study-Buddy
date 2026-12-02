"""Application service layer: orchestrates generation, retrieval, persistence and grading.

Every public method takes the acting ``user_id`` first; nothing here can touch another user's data.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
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
from study_buddy.generation import guardrails
from study_buddy.generation.grading import grade_quiz
from study_buddy.generation.service import (
    GenerationOutcome,
    QuestionAccepted,
    QuestionGenerator,
    RoundStarted,
)
from study_buddy.learning import scheduler
from study_buddy.llm.base import LLMClient
from study_buddy.observability import metrics
from study_buddy.observability.tracing import span
from study_buddy.persistence.repository import (
    DocumentInfo,
    QuizSummary,
    Repository,
    TopicProgress,
)
from study_buddy.rag.ingest import build_chunks
from study_buddy.rag.retrieval import Embedder, HybridRetriever, Reranker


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


class NoteHit(BaseModel):
    document_id: str
    chunk_index: int
    page: int | None
    score: float
    text: str


class StudyBuddyService:
    def __init__(
        self,
        *,
        settings: Settings,
        llm: LLMClient,
        repo: Repository,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self._s = settings
        self._repo = repo
        self._embedder = embedder
        self._reranker = reranker
        self._generator = QuestionGenerator(llm, settings)
        self._retrievers: dict[tuple[str, str], HybridRetriever] = {}

    # -- documents ----------------------------------------------------------------------------
    async def ingest_document(self, user_id: str, filename: str, data: bytes) -> DocumentInfo:
        if len(data) > self._s.max_upload_mb * 1024 * 1024:
            raise PayloadTooLargeError(f"File exceeds {self._s.max_upload_mb} MB limit.")
        doc_id = uuid4().hex[:12]
        with span("documents.ingest", **{"document.bytes": len(data)}):
            chunks = await asyncio.to_thread(
                build_chunks,
                doc_id,
                filename,
                data,
                size=self._s.chunk_size,
                overlap=self._s.chunk_overlap,
            )
            await asyncio.to_thread(self._repo.add_document, user_id, doc_id, filename, chunks)
        return DocumentInfo(
            id=doc_id, filename=filename, chunks=len(chunks), created_at=datetime.now(UTC)
        )

    async def list_documents(self, user_id: str) -> list[DocumentInfo]:
        return await asyncio.to_thread(self._repo.list_documents, user_id)

    async def list_quizzes(self, user_id: str, limit: int, offset: int) -> list[QuizSummary]:
        return await asyncio.to_thread(self._repo.list_quizzes, user_id, limit, offset)

    async def purge_user(self, user_id: str) -> None:
        """Erase an account and its data, including any cached retrievers."""
        await asyncio.to_thread(self._repo.delete_user, user_id)
        for key in [k for k in self._retrievers if k[0] == user_id]:
            del self._retrievers[key]

    async def delete_document(self, user_id: str, document_id: str) -> None:
        if not await asyncio.to_thread(self._repo.delete_document, user_id, document_id):
            raise NotFoundError(f"Document {document_id!r} not found.")
        self._retrievers.pop((user_id, document_id), None)

    async def _retriever(self, user_id: str, document_id: str) -> HybridRetriever:
        key = (user_id, document_id)  # keyed by owner so a cached retriever is never shared
        if key not in self._retrievers:
            chunks = await asyncio.to_thread(self._repo.get_chunks, user_id, document_id)
            if not chunks:
                raise NotFoundError(f"Document {document_id!r} not found.")
            self._retrievers[key] = await asyncio.to_thread(
                HybridRetriever,
                chunks,
                self._embedder,
                self._reranker,
                self._s.rerank_candidates,
            )
        return self._retrievers[key]

    async def search_notes(
        self, user_id: str, document_id: str, query: str, k: int | None = None
    ) -> list[NoteHit]:
        retriever = await self._retriever(user_id, document_id)
        k = k or self._s.retrieval_top_k
        reranked = self._reranker is not None
        with span("retrieval.search", **{"retrieval.k": k, "retrieval.reranked": reranked}):
            start = time.perf_counter()
            hits = await asyncio.to_thread(retriever.search, query, k)
            metrics.RETRIEVAL_LATENCY.labels(str(reranked).lower()).observe(
                time.perf_counter() - start
            )
        return [
            NoteHit(
                document_id=h.chunk.document_id,
                chunk_index=h.chunk.index,
                page=h.chunk.page,
                score=round(h.score, 5),
                text=h.chunk.text,
            )
            for h in hits
        ]

    # -- quizzes ------------------------------------------------------------------------------
    async def prepare_context(self, user_id: str, req: QuizRequest) -> str | None:
        guardrails.screen_topic(req.topic, enabled=self._s.guardrails_enabled)
        if not req.document_id:
            return None
        hits = await self.search_notes(user_id, req.document_id, req.topic)
        context = "\n\n".join(h.text for h in hits)
        return guardrails.sanitize_context(context, enabled=self._s.guardrails_enabled).text

    async def _persist(
        self, user_id: str, req: QuizRequest, outcome: GenerationOutcome
    ) -> QuizOutcome:
        quiz = Quiz(
            topic=req.topic.strip(),
            difficulty=req.difficulty,
            question_type=req.question_type,
            document_id=req.document_id,
            questions=outcome.questions,
        )
        await asyncio.to_thread(self._repo.save_quiz, user_id, quiz)
        return QuizOutcome(quiz=quiz, stats=outcome.stats, warnings=outcome.warnings)

    async def create_quiz(self, user_id: str, req: QuizRequest) -> QuizOutcome:
        attrs = {"quiz.type": req.question_type.value, "quiz.n": req.num_questions}
        with span("quiz.create", **attrs):
            context = await self.prepare_context(user_id, req)
            outcome = await self._generator.generate(
                topic=req.topic,
                difficulty=req.difficulty,
                question_type=req.question_type,
                count=min(req.num_questions, self._s.max_questions),
                context=context,
            )
            return await self._persist(user_id, req, outcome)

    async def stream_quiz(
        self, user_id: str, req: QuizRequest, context: str | None
    ) -> AsyncIterator[RoundStarted | QuestionAccepted | QuizOutcome]:
        """Like ``create_quiz`` but yields each accepted question as it clears the quality gates.

        Call ``prepare_context`` first (outside the stream) so guardrail and not-found errors
        surface as proper HTTP errors instead of an in-stream event.
        """
        async for event in self._generator.generate_stream(
            topic=req.topic,
            difficulty=req.difficulty,
            question_type=req.question_type,
            count=min(req.num_questions, self._s.max_questions),
            context=context,
        ):
            if isinstance(event, GenerationOutcome):
                yield await self._persist(user_id, req, event)
            else:
                yield event

    async def get_quiz(self, user_id: str, quiz_id: str) -> Quiz:
        quiz = await asyncio.to_thread(self._repo.get_quiz, user_id, quiz_id)
        if quiz is None:
            raise NotFoundError(f"Quiz {quiz_id!r} not found.")
        return quiz

    async def grade(self, user_id: str, quiz_id: str, answers: dict[str, str]) -> GradeResult:
        quiz = await self.get_quiz(user_id, quiz_id)
        result = grade_quiz(quiz, answers)

        topic_key = quiz.topic.casefold()
        state = await asyncio.to_thread(self._repo.get_review_state, user_id, topic_key)
        new_state, next_at = scheduler.review(
            self._s.scheduler,
            state,
            result.percentage,
            datetime.now(UTC),
            retention=self._s.target_retention,
        )
        await asyncio.to_thread(
            lambda: self._repo.record_attempt(
                user_id=user_id,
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

    async def progress(self, user_id: str) -> list[TopicProgress]:
        return await asyncio.to_thread(self._repo.list_progress, user_id, datetime.now(UTC))
