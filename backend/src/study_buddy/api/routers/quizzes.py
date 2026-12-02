from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from study_buddy.api.deps import ServiceDep, UserDep
from study_buddy.api.schemas import GradeRequest, PublicQuestion, QuizCreated, QuizPublic
from study_buddy.domain.models import GradeResult
from study_buddy.exceptions import StudyBuddyError
from study_buddy.generation.service import QuestionAccepted, RoundStarted
from study_buddy.persistence.repository import QuizSummary
from study_buddy.services import QuizOutcome, QuizRequest

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("", response_model=list[QuizSummary])
async def list_quizzes(
    service: ServiceDep,
    user: UserDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[QuizSummary]:
    """Quiz history, newest first, with the latest score for each."""
    return await service.list_quizzes(user, limit, offset)


@router.post("", response_model=QuizCreated, status_code=201)
async def create_quiz(body: QuizRequest, service: ServiceDep, user: UserDep) -> QuizCreated:
    outcome = await service.create_quiz(user, body)
    return QuizCreated(
        quiz=QuizPublic.from_quiz(outcome.quiz), stats=outcome.stats, warnings=outcome.warnings
    )


@router.post("/stream", response_class=StreamingResponse)
async def stream_quiz(body: QuizRequest, service: ServiceDep, user: UserDep) -> StreamingResponse:
    """Server-Sent Events: ``round`` -> ``question``* -> ``done`` (or ``error``)."""
    context = await service.prepare_context(user, body)  # fail fast with a real HTTP status

    async def events() -> AsyncIterator[str]:
        try:
            async for ev in service.stream_quiz(user, body, context):
                if isinstance(ev, RoundStarted):
                    yield _sse("round", {"round": ev.round, "accepted": ev.accepted})
                elif isinstance(ev, QuestionAccepted):
                    yield _sse("question", PublicQuestion.from_question(ev.question).model_dump())
                elif isinstance(ev, QuizOutcome):
                    yield _sse(
                        "done",
                        QuizCreated(
                            quiz=QuizPublic.from_quiz(ev.quiz),
                            stats=ev.stats,
                            warnings=ev.warnings,
                        ).model_dump(mode="json"),
                    )
        except StudyBuddyError as exc:
            yield _sse("error", {"code": exc.code, "message": str(exc)})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{quiz_id}", response_model=QuizPublic)
async def get_quiz(quiz_id: str, service: ServiceDep, user: UserDep) -> QuizPublic:
    return QuizPublic.from_quiz(await service.get_quiz(user, quiz_id))


@router.post("/{quiz_id}/grade", response_model=GradeResult)
async def grade_quiz(
    quiz_id: str, body: GradeRequest, service: ServiceDep, user: UserDep
) -> GradeResult:
    return await service.grade(user, quiz_id, body.answers)
