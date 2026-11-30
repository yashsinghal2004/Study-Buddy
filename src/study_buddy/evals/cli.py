"""`study-buddy-eval`: run evals and fail (exit 1) when quality thresholds are not met."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from study_buddy.config import Settings
from study_buddy.domain.models import QuestionType
from study_buddy.evals import runner
from study_buddy.llm.factory import build_llm


async def _run(args: argparse.Namespace) -> int:
    settings = Settings(llm_provider=args.provider, llm_retry_wait_s=0.5)
    llm = build_llm(settings)
    datasets = Path(args.datasets)

    retriever, _ = runner.build_corpus(datasets, settings)
    retrieval = runner.evaluate_retrieval(
        retriever, runner.load_json(datasets / "retrieval_cases.json")
    )
    cases = runner.load_json(datasets / "generation_cases.json")
    generation = {
        qt.value: await runner.evaluate_generation(
            llm, settings, retriever, cases, question_type=qt, judge=args.judge
        )
        for qt in (QuestionType.MCQ, QuestionType.FILL_BLANK)
    }

    markdown = runner.to_markdown(args.provider, retrieval, generation)
    print(markdown)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(markdown, encoding="utf-8")
    (out / "report.json").write_text(
        json.dumps(runner.report_dict(args.provider, retrieval, generation), indent=2),
        encoding="utf-8",
    )

    failures: list[str] = []
    if retrieval.hit_at_3 < args.min_hit3:
        failures.append(f"retrieval hit@3 {retrieval.hit_at_3} < {args.min_hit3}")
    for kind, g in generation.items():
        if g.acceptance_rate < args.min_acceptance:
            failures.append(f"{kind} acceptance {g.acceptance_rate} < {args.min_acceptance}")
        if g.grounded_answer_rate < args.min_grounded:
            failures.append(f"{kind} grounded {g.grounded_answer_rate} < {args.min_grounded}")
        if args.judge and g.judge and min(g.judge.values()) < args.min_judge:
            failures.append(f"{kind} judge {g.judge} < {args.min_judge}")
    for f in failures:
        print(f"EVAL GATE FAILED: {f}", file=sys.stderr)
    return 1 if failures else 0


def main() -> None:
    p = argparse.ArgumentParser(description="Study Buddy evaluation harness")
    p.add_argument("--provider", choices=["fake", "groq"], default="fake")
    p.add_argument("--datasets", default="evals/datasets")
    p.add_argument("--out", default="eval_reports")
    p.add_argument("--judge", action="store_true", help="LLM-as-judge scoring (uses the provider)")
    p.add_argument("--min-hit3", type=float, default=0.9)
    p.add_argument("--min-acceptance", type=float, default=0.9)
    p.add_argument("--min-grounded", type=float, default=0.95)
    p.add_argument("--min-judge", type=float, default=3.5)
    sys.exit(asyncio.run(_run(p.parse_args())))


if __name__ == "__main__":
    main()
