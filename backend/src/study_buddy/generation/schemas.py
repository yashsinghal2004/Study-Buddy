"""Model-facing schemas.

These are intentionally lenient (plain types, no cross-field rules) so that one bad question
does not invalidate a whole structured-output response. Strict validation happens when drafts
are promoted to domain models, and invalid drafts are counted and rejected individually.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MCQDraft(BaseModel):
    question: str = Field(description="A clear, self-contained question")
    options: list[str] = Field(description="Exactly 4 distinct answer options")
    correct_index: int = Field(description="0-based index of the correct option")
    explanation: str = Field(default="", description="One or two sentences explaining the answer")


class FillBlankDraft(BaseModel):
    question: str = Field(description="A sentence containing ___ where the answer belongs")
    answer: str = Field(description="The word or short phrase that fills the blank")
    accepted_answers: list[str] = Field(
        default_factory=list, description="Other acceptable spellings or synonyms"
    )
    explanation: str = Field(default="", description="One or two sentences explaining the answer")


class MCQBatch(BaseModel):
    questions: list[MCQDraft]


class FillBlankBatch(BaseModel):
    questions: list[FillBlankDraft]


class JudgeVerdict(BaseModel):
    """LLM-as-judge rubric. Scores are 1 (bad) to 5 (excellent)."""

    correctness: int = Field(ge=1, le=5, description="Is the marked answer actually correct?")
    clarity: int = Field(ge=1, le=5, description="Is the question unambiguous and well written?")
    difficulty_fit: int = Field(ge=1, le=5, description="Does it match the requested difficulty?")
    faithfulness: int = Field(
        ge=1,
        le=5,
        description="Is every claim in the question and answer supported by the context?",
    )
    rationale: str = ""
