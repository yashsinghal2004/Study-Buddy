"""SQLAlchemy 2.0 persistence (SQLite by default, Postgres or any SQLAlchemy URL in production).

Every row that belongs to a person carries a ``user_id`` and every query is scoped by it, so one
user can never read another user's documents, quizzes or review schedule.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    delete,
    func,
    select,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from study_buddy.domain.models import Chunk, Quiz
from study_buddy.exceptions import ConflictError
from study_buddy.learning.state import ReviewState


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(tzinfo=None) if dt.tzinfo else dt


def _percent(attempt: AttemptRow | None) -> float | None:
    if attempt is None or not attempt.total:
        return None
    return round(100 * attempt.correct / attempt.total, 1)


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(DateTime)


class QuizRow(Base):
    __tablename__ = "quizzes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    topic: Mapped[str] = mapped_column(String(200), index=True)
    difficulty: Mapped[str] = mapped_column(String(16), default="medium")
    question_type: Mapped[str] = mapped_column(String(16), default="mcq")
    num_questions: Mapped[int] = mapped_column(Integer, default=0)
    document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class DocumentRow(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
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
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    quiz_id: Mapped[str] = mapped_column(String(32), index=True)
    topic: Mapped[str] = mapped_column(String(200), index=True)
    correct: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class TopicStatRow(Base):
    __tablename__ = "topic_stats"
    user_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(String(200), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    avg_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    # SM-2 state
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[int] = mapped_column(Integer, default=0)
    # FSRS state
    stability: Mapped[float] = mapped_column(Float, default=0.0)
    difficulty: Mapped[float] = mapped_column(Float, default=0.0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)
    last_review_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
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
    document_id: str | None = None  # notes the latest quiz on this topic was built from


class QuizSummary(BaseModel):
    id: str
    topic: str
    difficulty: str
    question_type: str
    num_questions: int
    document_id: str | None
    created_at: datetime
    attempts: int
    last_percentage: float | None


class UserRecord(BaseModel):
    id: str
    email: str
    password_hash: str


class Repository:
    def __init__(self, database_url: str, *, create_schema: bool = True) -> None:
        """`create_schema=False` means the schema is owned by Alembic (`alembic upgrade head`)."""
        if database_url.startswith("sqlite:///") and ":memory:" not in database_url:
            Path(database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self._engine: Engine = create_engine(database_url, future=True, pool_pre_ping=True)
        self._session = sessionmaker(self._engine, expire_on_commit=False)
        if create_schema:
            Base.metadata.create_all(self._engine)

    def dispose(self) -> None:
        self._engine.dispose()

    def ping(self) -> bool:
        with self._engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True

    # -- users --------------------------------------------------------------------------------
    def create_user(self, user_id: str, email: str, password_hash: str) -> None:
        try:
            with self._session.begin() as s:
                s.add(
                    UserRow(
                        id=user_id,
                        email=email,
                        password_hash=password_hash,
                        created_at=_naive(datetime.now(UTC)),
                    )
                )
        except IntegrityError as exc:
            raise ConflictError("An account with this email already exists.") from exc

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._session() as s:
            row = s.scalars(select(UserRow).where(UserRow.email == email)).first()
            if row is None:
                return None
            return UserRecord(id=row.id, email=row.email, password_hash=row.password_hash)

    def get_user(self, user_id: str) -> UserRecord | None:
        with self._session() as s:
            row = s.get(UserRow, user_id)
            if row is None:
                return None
            return UserRecord(id=row.id, email=row.email, password_hash=row.password_hash)

    def user_exists(self, user_id: str) -> bool:
        with self._session() as s:
            return s.get(UserRow, user_id) is not None

    def update_password(self, user_id: str, password_hash: str) -> None:
        with self._session.begin() as s:
            row = s.get(UserRow, user_id)
            if row is not None:
                row.password_hash = password_hash

    def delete_user(self, user_id: str) -> None:
        """Erase an account and everything it owns (notes, quizzes, attempts, schedule)."""
        with self._session.begin() as s:
            doc_ids = select(DocumentRow.id).where(DocumentRow.user_id == user_id)
            s.execute(delete(ChunkRow).where(ChunkRow.document_id.in_(doc_ids)))
            for model in (DocumentRow, AttemptRow, QuizRow, TopicStatRow):
                s.execute(delete(model).where(model.user_id == user_id))
            s.execute(delete(UserRow).where(UserRow.id == user_id))

    # -- quizzes ------------------------------------------------------------------------------
    def save_quiz(self, user_id: str, quiz: Quiz) -> None:
        with self._session.begin() as s:
            s.add(
                QuizRow(
                    id=quiz.id,
                    user_id=user_id,
                    topic=quiz.topic,
                    difficulty=quiz.difficulty.value,
                    question_type=quiz.question_type.value,
                    num_questions=len(quiz.questions),
                    document_id=quiz.document_id,
                    payload=quiz.model_dump(mode="json"),
                    created_at=_naive(quiz.created_at),
                )
            )

    def get_quiz(self, user_id: str, quiz_id: str) -> Quiz | None:
        with self._session() as s:
            row = s.get(QuizRow, quiz_id)
            if row is None or row.user_id != user_id:
                return None
            return Quiz.model_validate(row.payload)

    def list_quizzes(self, user_id: str, limit: int = 30, offset: int = 0) -> list[QuizSummary]:
        """Newest first, with the latest score per quiz. Never loads the question payloads."""
        with self._session() as s:
            rows = s.scalars(
                select(QuizRow)
                .where(QuizRow.user_id == user_id)
                .order_by(QuizRow.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            attempts: dict[str, list[AttemptRow]] = {}
            if rows:
                found = s.scalars(
                    select(AttemptRow)
                    .where(AttemptRow.user_id == user_id)
                    .where(AttemptRow.quiz_id.in_([r.id for r in rows]))
                    .order_by(AttemptRow.id)
                ).all()
                for a in found:
                    attempts.setdefault(a.quiz_id, []).append(a)
            out = []
            for r in rows:
                tries = attempts.get(r.id, [])
                last = tries[-1] if tries else None
                out.append(
                    QuizSummary(
                        id=r.id,
                        topic=r.topic,
                        difficulty=r.difficulty,
                        question_type=r.question_type,
                        num_questions=r.num_questions,
                        document_id=r.document_id,
                        created_at=_utc(r.created_at),
                        attempts=len(tries),
                        last_percentage=_percent(last),
                    )
                )
            return out

    # -- documents ----------------------------------------------------------------------------
    def add_document(
        self, user_id: str, document_id: str, filename: str, chunks: list[Chunk]
    ) -> None:
        with self._session.begin() as s:
            s.add(
                DocumentRow(
                    id=document_id,
                    user_id=user_id,
                    filename=filename,
                    created_at=_naive(datetime.now(UTC)),
                )
            )
            s.add_all(
                ChunkRow(id=c.id, document_id=document_id, idx=c.index, page=c.page, body=c.text)
                for c in chunks
            )

    def get_chunks(self, user_id: str, document_id: str) -> list[Chunk]:
        """Chunks of a document, or [] if it does not exist *or belongs to someone else*."""
        with self._session() as s:
            doc = s.get(DocumentRow, document_id)
            if doc is None or doc.user_id != user_id:
                return []
            rows = s.scalars(
                select(ChunkRow).where(ChunkRow.document_id == document_id).order_by(ChunkRow.idx)
            ).all()
            return [
                Chunk(id=r.id, document_id=r.document_id, index=r.idx, page=r.page, text=r.body)
                for r in rows
            ]

    def delete_document(self, user_id: str, document_id: str) -> bool:
        """Delete a document and its chunks. False if it does not exist or is not the user's."""
        with self._session.begin() as s:
            doc = s.get(DocumentRow, document_id)
            if doc is None or doc.user_id != user_id:
                return False
            s.execute(delete(ChunkRow).where(ChunkRow.document_id == document_id))
            s.delete(doc)
            return True

    def list_documents(self, user_id: str) -> list[DocumentInfo]:
        with self._session() as s:
            docs = s.scalars(
                select(DocumentRow)
                .where(DocumentRow.user_id == user_id)
                .order_by(DocumentRow.created_at.desc())
            ).all()
            counts: dict[str, int] = {}
            if docs:
                counts = dict(
                    s.execute(
                        select(ChunkRow.document_id, func.count())
                        .where(ChunkRow.document_id.in_([d.id for d in docs]))
                        .group_by(ChunkRow.document_id)
                    ).all()
                )
            return [
                DocumentInfo(
                    id=d.id,
                    filename=d.filename,
                    chunks=counts.get(d.id, 0),
                    created_at=_utc(d.created_at),
                )
                for d in docs
            ]

    # -- learning progress --------------------------------------------------------------------
    def get_review_state(self, user_id: str, topic: str) -> ReviewState:
        with self._session() as s:
            row = s.get(TopicStatRow, (user_id, topic))
            if row is None:
                return ReviewState()
            return ReviewState(
                repetitions=row.repetitions,
                ease_factor=row.ease_factor,
                interval_days=row.interval_days,
                stability=row.stability,
                difficulty=row.difficulty,
                lapses=row.lapses,
                last_review=_utc(row.last_review_at) if row.last_review_at else None,
            )

    def record_attempt(
        self,
        *,
        user_id: str,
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
                    user_id=user_id,
                    quiz_id=quiz_id,
                    topic=topic,
                    correct=correct,
                    total=total,
                    created_at=_naive(datetime.now(UTC)),
                )
            )
            row = s.get(TopicStatRow, (user_id, topic)) or TopicStatRow(
                user_id=user_id, topic=topic, attempts=0, avg_percentage=0.0
            )
            row.avg_percentage = (row.avg_percentage * row.attempts + percentage) / (
                row.attempts + 1
            )
            row.attempts += 1
            row.repetitions = state.repetitions
            row.ease_factor = state.ease_factor
            row.interval_days = state.interval_days
            row.stability = state.stability
            row.difficulty = state.difficulty
            row.lapses = state.lapses
            row.last_review_at = _naive(state.last_review) if state.last_review else None
            row.next_review_at = _naive(next_review_at)
            s.merge(row)

    def list_progress(self, user_id: str, now: datetime) -> list[TopicProgress]:
        with self._session() as s:
            rows = s.scalars(
                select(TopicStatRow)
                .where(TopicStatRow.user_id == user_id)
                .order_by(TopicStatRow.next_review_at)
            ).all()
            latest_doc: dict[str, str | None] = {}
            if rows:
                for topic, doc_id in s.execute(
                    select(QuizRow.topic, QuizRow.document_id)
                    .where(QuizRow.user_id == user_id)
                    .where(func.lower(QuizRow.topic).in_([r.topic.lower() for r in rows]))
                    .order_by(QuizRow.created_at.desc())
                ).all():
                    # stats are keyed by the casefolded topic; quizzes keep the user's casing
                    latest_doc.setdefault(topic.casefold(), doc_id)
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
                        document_id=latest_doc.get(r.topic),
                    )
                )
            return out
