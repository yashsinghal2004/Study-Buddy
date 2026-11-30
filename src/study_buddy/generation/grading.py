"""Answer grading. Pure functions: no I/O, trivially testable."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from study_buddy.domain.models import (
    FillBlankQuestion,
    GradeResult,
    MCQQuestion,
    Question,
    QuestionResult,
    Quiz,
)

_NON_ALNUM = re.compile(r"[^a-z0-9 ]+")
_FUZZY_THRESHOLD = 0.88  # tolerates a typo in longer answers, not a different word


def normalise(text: str) -> str:
    return " ".join(_NON_ALNUM.sub(" ", text.casefold()).split())


def _fill_matches(question: FillBlankQuestion, given: str) -> bool:
    guess = normalise(given)
    if not guess:
        return False
    for candidate in [question.answer, *question.accepted_answers]:
        target = normalise(candidate)
        if guess == target:
            return True
        if len(target) >= 5 and SequenceMatcher(None, guess, target).ratio() >= _FUZZY_THRESHOLD:
            return True
    return False


def is_correct(question: Question, given: str | None) -> bool:
    if given is None:
        return False
    if isinstance(question, MCQQuestion):
        return normalise(given) == normalise(question.correct_answer)
    return _fill_matches(question, given)


def grade_quiz(quiz: Quiz, answers: dict[str, str]) -> GradeResult:
    results = []
    for q in quiz.questions:
        given = answers.get(q.id)
        results.append(
            QuestionResult(
                question_id=q.id,
                question=q.question,
                user_answer=given,
                correct_answer=q.correct_answer,
                is_correct=is_correct(q, given),
                explanation=q.explanation,
            )
        )
    correct = sum(r.is_correct for r in results)
    total = len(results)
    return GradeResult(
        quiz_id=quiz.id,
        topic=quiz.topic,
        correct=correct,
        total=total,
        percentage=round(100 * correct / total, 1) if total else 0.0,
        results=results,
    )
