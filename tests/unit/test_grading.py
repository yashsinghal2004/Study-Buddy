from study_buddy.domain.models import (
    Difficulty,
    FillBlankQuestion,
    MCQQuestion,
    QuestionType,
    Quiz,
)
from study_buddy.generation.grading import grade_quiz, is_correct, normalise


def _fill(answer: str = "Paris", accepted: list[str] | None = None) -> FillBlankQuestion:
    return FillBlankQuestion(
        question="The capital of France is ___.", answer=answer, accepted_answers=accepted or []
    )


def test_normalise() -> None:
    assert normalise("  The  Answer!! ") == "the answer"


def test_fill_exact_and_case_insensitive() -> None:
    q = _fill()
    assert is_correct(q, "paris") and is_correct(q, " PARIS. ")


def test_fill_accepts_alternatives() -> None:
    assert is_correct(_fill("USA", ["United States"]), "united states")


def test_fill_tolerates_typo_in_long_answer_only() -> None:
    assert is_correct(_fill("photosynthesis"), "photosyntesis")
    assert not is_correct(_fill("cat"), "car")


def test_fill_blank_and_none_are_wrong() -> None:
    assert not is_correct(_fill(), "")
    assert not is_correct(_fill(), None)


def test_mcq_grading_and_score() -> None:
    mcq = MCQQuestion(question="What is 2 + 2?", options=["3", "4", "5", "6"], correct_index=1)
    fill = _fill()
    quiz = Quiz(
        topic="t",
        difficulty=Difficulty.EASY,
        question_type=QuestionType.MCQ,
        questions=[mcq, fill],
    )
    result = grade_quiz(quiz, {mcq.id: "4", fill.id: "London"})
    assert (result.correct, result.total, result.percentage) == (1, 2, 50.0)
    assert result.results[1].correct_answer == "Paris"


def test_unanswered_questions_score_zero() -> None:
    quiz = Quiz(
        topic="t",
        difficulty=Difficulty.EASY,
        question_type=QuestionType.FILL_BLANK,
        questions=[_fill()],
    )
    assert grade_quiz(quiz, {}).percentage == 0.0
