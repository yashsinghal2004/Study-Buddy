from pathlib import Path

from study_buddy.config import Settings
from study_buddy.domain.models import QuestionType
from study_buddy.evals import runner
from study_buddy.llm.fake import FakeLLM

DATASETS = Path(__file__).resolve().parents[2] / "evals" / "datasets"


def test_retrieval_quality_gate(settings: Settings) -> None:
    retriever, _ = runner.build_corpus(DATASETS, settings)
    report = runner.evaluate_retrieval(
        retriever, runner.load_json(DATASETS / "retrieval_cases.json")
    )
    assert report.hit_at_3 >= 0.9 and report.mrr >= 0.8


async def test_generation_pipeline_gate(settings: Settings) -> None:
    retriever, _ = runner.build_corpus(DATASETS, settings)
    cases = runner.load_json(DATASETS / "generation_cases.json")
    for qtype in QuestionType:
        report = await runner.evaluate_generation(
            FakeLLM(), settings, retriever, cases, question_type=qtype, judge=True
        )
        assert report.acceptance_rate >= 0.9
        assert report.grounded_answer_rate >= 0.95
        assert report.judge["correctness"] >= 3.5
