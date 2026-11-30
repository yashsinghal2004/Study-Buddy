import pytest
from pydantic import ValidationError

from study_buddy.domain.models import FillBlankQuestion, MCQQuestion


def test_mcq_valid() -> None:
    q = MCQQuestion(question="What is 2 + 2?", options=["3", "4", "5", "6"], correct_index=1)
    assert q.correct_answer == "4"


@pytest.mark.parametrize(
    "options",
    [["a", "b", "c"], ["a", "a", "b", "c"], ["a", "b", "c", " "], ["A", "a", "b", "c"]],
)
def test_mcq_rejects_bad_options(options: list[str]) -> None:
    with pytest.raises(ValidationError):
        MCQQuestion(question="Pick the right one", options=options, correct_index=0)


def test_mcq_rejects_out_of_range_index() -> None:
    with pytest.raises(ValidationError):
        MCQQuestion(question="Pick the right one", options=["a", "b", "c", "d"], correct_index=4)


def test_fill_blank_normalises_underscores() -> None:
    q = FillBlankQuestion(question="The capital of France is _____.", answer="Paris")
    assert "___" in q.question and "____" not in q.question


def test_fill_blank_requires_blank() -> None:
    with pytest.raises(ValidationError):
        FillBlankQuestion(question="The capital of France is Paris.", answer="Paris")
