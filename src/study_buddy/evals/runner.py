"""Evaluation harness: retrieval quality and generation quality, with optional LLM judge."""

from __future__ import annotations

import json
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from study_buddy.config import Settings
from study_buddy.domain.models import Chunk, Difficulty, QuestionType
from study_buddy.generation import prompts, quality
from study_buddy.generation.schemas import JudgeVerdict
from study_buddy.generation.service import QuestionGenerator
from study_buddy.llm.base import LLMClient
from study_buddy.rag.ingest import chunk_text
from study_buddy.rag.retrieval import Embedder, HybridRetriever


@dataclass
class RetrievalReport:
    cases: int
    hit_at_1: float
    hit_at_3: float
    mrr: float


@dataclass
class GenerationReport:
    cases: int
    questions_requested: int
    acceptance_rate: float
    duplicate_rate: float
    invalid_rate: float
    ungrounded_rate: float
    grounded_answer_rate: float
    mean_latency_s: float
    total_tokens: int
    judge: dict[str, float] = field(default_factory=dict)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_corpus(
    datasets: Path, settings: Settings, embedder: Embedder | None = None
) -> tuple[HybridRetriever, dict[str, str]]:
    docs = load_json(datasets / "corpus.json")
    chunks: list[Chunk] = []
    for doc in docs:
        for piece in chunk_text(
            doc["text"], size=settings.chunk_size, overlap=settings.chunk_overlap
        ):
            chunks.append(Chunk(document_id=doc["id"], index=len(chunks), text=piece))
    return HybridRetriever(chunks, embedder), {d["id"]: d["text"] for d in docs}


def evaluate_retrieval(retriever: HybridRetriever, cases: list[dict[str, str]]) -> RetrievalReport:
    h1 = h3 = 0
    rr: list[float] = []
    for case in cases:
        ranked_docs: list[str] = []
        for hit in retriever.search(case["query"], k=10):
            if hit.chunk.document_id not in ranked_docs:
                ranked_docs.append(hit.chunk.document_id)
        target = case["relevant_doc"]
        rank = ranked_docs.index(target) + 1 if target in ranked_docs else None
        h1 += rank == 1
        h3 += rank is not None and rank <= 3
        rr.append(1 / rank if rank else 0.0)
    n = len(cases)
    return RetrievalReport(n, round(h1 / n, 3), round(h3 / n, 3), round(sum(rr) / n, 3))


async def evaluate_generation(
    llm: LLMClient,
    settings: Settings,
    retriever: HybridRetriever,
    cases: list[dict[str, str]],
    *,
    question_type: QuestionType,
    questions_per_case: int = 4,
    judge: bool = False,
) -> GenerationReport:
    generator = QuestionGenerator(llm, settings)
    requested = accepted = invalid = dup = ungrounded = tokens = 0
    latencies: list[float] = []
    grounded_flags: list[bool] = []
    scores: dict[str, list[int]] = {"correctness": [], "clarity": [], "difficulty_fit": []}

    for case in cases:
        hits = retriever.search(case["topic"], k=settings.retrieval_top_k)
        context = "\n\n".join(h.chunk.text for h in hits)
        outcome = await generator.generate(
            topic=case["topic"],
            difficulty=Difficulty(case["difficulty"]),
            question_type=question_type,
            count=questions_per_case,
            context=context,
        )
        s = outcome.stats
        requested += questions_per_case
        accepted += s.accepted
        invalid += s.rejected_invalid
        dup += s.rejected_duplicate
        ungrounded += s.rejected_ungrounded
        tokens += s.input_tokens + s.output_tokens
        latencies.append(s.llm_latency_s)
        for q in outcome.questions:
            overlap = quality.grounding_overlap(q.correct_answer, context)
            grounded_flags.append(overlap >= settings.grounding_min_overlap)
            if judge:
                verdict = (
                    await llm.generate_structured(
                        system=prompts.JUDGE_SYSTEM_PROMPT,
                        user=prompts.build_judge_prompt(
                            question_text=q.question,
                            answer=q.correct_answer,
                            difficulty=case["difficulty"],
                            context=context,
                        ),
                        schema=JudgeVerdict,
                    )
                ).parsed
                for key in scores:
                    scores[key].append(getattr(verdict, key))

    attempted = accepted + invalid + dup + ungrounded or 1
    return GenerationReport(
        cases=len(cases),
        questions_requested=requested,
        acceptance_rate=round(accepted / requested, 3),
        duplicate_rate=round(dup / attempted, 3),
        invalid_rate=round(invalid / attempted, 3),
        ungrounded_rate=round(ungrounded / attempted, 3),
        grounded_answer_rate=round(sum(grounded_flags) / (len(grounded_flags) or 1), 3),
        mean_latency_s=round(statistics.fmean(latencies), 3) if latencies else 0.0,
        total_tokens=tokens,
        judge={k: round(statistics.fmean(v), 2) for k, v in scores.items() if v},
    )


def to_markdown(
    provider: str, retrieval: RetrievalReport, generation: dict[str, GenerationReport]
) -> str:
    lines = [
        f"## Eval report (provider: `{provider}`, prompt `{prompts.PROMPT_VERSION}`)",
        "",
        "### Retrieval",
        "| cases | hit@1 | hit@3 | MRR |",
        "|---|---|---|---|",
        f"| {retrieval.cases} | {retrieval.hit_at_1} | {retrieval.hit_at_3} | {retrieval.mrr} |",
        "",
        "### Generation",
        "| type | requested | accepted | invalid | duplicate | ungrounded | grounded answers |"
        " latency (s) | tokens |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for kind, g in generation.items():
        lines.append(
            f"| {kind} | {g.questions_requested} | {g.acceptance_rate} | {g.invalid_rate} |"
            f" {g.duplicate_rate} | {g.ungrounded_rate} | {g.grounded_answer_rate} |"
            f" {g.mean_latency_s} | {g.total_tokens} |"
        )
        if g.judge:
            lines.append(f"| &nbsp;judge (1-5) | | | | | | | {g.judge} | |")
    return "\n".join(lines) + "\n"


def report_dict(
    provider: str, retrieval: RetrievalReport, generation: dict[str, GenerationReport]
) -> dict[str, Any]:
    return {
        "provider": provider,
        "prompt_version": prompts.PROMPT_VERSION,
        "retrieval": asdict(retrieval),
        "generation": {k: asdict(v) for k, v in generation.items()},
    }
