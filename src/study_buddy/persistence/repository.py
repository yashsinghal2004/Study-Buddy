"""SQLAlchemy 2.0 persistence (SQLite by default, any SQLAlchemy URL in production)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy import JSON, DateTime, Float, Integer, String, Text, create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from study_buddy.domain.models import Chunk, Quiz
from study_buddy.learning.sm2 import ReviewState


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    pass


class QuizRow(Base):
    __tablename__ = "quizzes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(String(200), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DocumentRow(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class ChunkRow(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(32), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    body: Mapped[str] = mapped_column(Text)


class AttemptRow(Base):
    __tablename__ = "attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quiz_id: Mapped[str] = mapped_column(String(32), index=True)
    topic: Mapped[str] = mapped_column(String(200), index=True)
    correct: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class TopicStatRow(Base):
    __tablename__ = "topic_stats"
    topic: Mapped[str] = mapped_column(String(200), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    avg_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[int] = mapped_column(Integer, default=0)
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class DocumentInfo(BaseModel):
    id: str
    filename: str
    chunks: int
    created_at: datetime


class TopicProgress(BaseModel):
    topic: str
    attempts: int
    avg_percentage: float
    next_review_at: datetime | None
    due: bool


class Repository:
    def __init__(self, database_url: str) -> None:
        if database_url.startswith("sqlite:///") and ":memory:" not in database_url:
            Path(database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self._engine: Engine = create_engine(database_url, future=True)
        self._session = sessionmaker(self._engine, expire_on_commit=False)
        Base.metadata.create_all(self._engine)

    def dispose(self) -> None:
        self._engine.dispose()

    def ping(self) -> bool:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True

    # -- quizzes ------------------------------------------------------------------------------
    def save_quiz(self, quiz: Quiz) -> None:
        with self._session.begin() as s:
            s.add(
                QuizRow(
                    id=quiz.id,
                    topic=quiz.topic,
                    payload=quiz.model_dump(mode="json"),
                    created_at=quiz.created_at.replace(tzinfo=None),
                )
            )

    def get_quiz(self, quiz_id: str) -> Quiz | None:
        with self._session() as s:
            row = s.get(QuizRow, quiz_id)
            return Quiz.model_validate(row.payload) if row else None

    # -- documents ----------------------------------------------------------------------------
    def add_document(self, document_id: str, filename: str, chunks: list[Chunk]) -> None:
        with self._session.begin() as s:
            s.add(
                DocumentRow(
                    id=document_id,
                    filename=filename,
                    created_at=datetime.now(UTC).replace(tzinfo=None),
                )
            )
            s.add_all(
                ChunkRow(id=c.id, document_id=document_id, idx=c.index, page=c.page, body=c.text)
                for c in chunks
            )

    def get_chunks(self, document_id: str) -> list[Chunk]:
        with self._session() as s:
            rows = s.scalars(
                select(ChunkRow).where(ChunkRow.document_id == document_id).order_by(ChunkRow.idx)
            ).all()
            return [
                Chunk(id=r.id, document_id=r.document_id, index=r.idx, page=r.page, text=r.body)
                for r in rows
            ]

    def list_documents(self) -> list[DocumentInfo]:
        with self._session() as s:
            docs = s.scalars(select(DocumentRow).order_by(DocumentRow.created_at.desc())).all()
            counts = {
                d.id: len(s.scalars(select(ChunkRow.id).where(ChunkRow.document_id == d.id)).all())
                for d in docs
            }
            return [
                DocumentInfo(
                    id=d.id, filename=d.filename, chunks=counts[d.id], created_at=_utc(d.created_at)
                )
                for d in docs
            ]

    # -- learning progress --------------------------------------------------------------------
    def get_review_state(self, topic: str) -> tuple[ReviewState, int, float]:
        with self._session() as s:
            row = s.get(TopicStatRow, topic)
            if row is None:
                return ReviewState(), 0, 0.0
            return (
                ReviewState(row.repetitions, row.ease_factor, row.interval_days),
                row.attempts,
                row.avg_percentage,
            )

    def record_attempt(
        self,
        *,
        quiz_id: str,
        topic: str,
        correct: int,
        total: int,
        percentage: float,
        state: ReviewState,
        next_review_at: datetime,
    ) -> None:
        with self._session.begin() as s:
            s.add(
                AttemptRow(
                    quiz_id=quiz_id,
                    topic=topic,
                    correct=correct,
                    total=total,
                    created_at=datetime.now(UTC).replace(tzinfo=None),
                )
            )
            row = s.get(TopicStatRow, topic) or TopicStatRow(
                topic=topic, attempts=0, avg_percentage=0.0
            )
            row.avg_percentage = (row.avg_percentage * row.attempts + percentage) / (
                row.attempts + 1
            )
            row.attempts += 1
            row.repetitions = state.repetitions
            row.ease_factor = state.ease_factor
            row.interval_days = state.interval_days
            row.next_review_at = next_review_at.replace(tzinfo=None)
            s.merge(row)

    def list_progress(self, now: datetime) -> list[TopicProgress]:
        with self._session() as s:
            rows = s.scalars(select(TopicStatRow).order_by(TopicStatRow.next_review_at)).all()
            out = []
            for r in rows:
                nxt = _utc(r.next_review_at) if r.next_review_at else None
                out.append(
                    TopicProgress(
                        topic=r.topic,
                        attempts=r.attempts,
                        avg_percentage=round(r.avg_percentage, 1),
                        next_review_at=nxt,
                        due=bool(nxt and nxt <= now),
                    )
                )
            return out
