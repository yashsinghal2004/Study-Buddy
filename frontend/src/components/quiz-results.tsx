"use client";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card, Progress } from "@/components/ui/primitives";
import type { GradeResult, Quiz } from "@/lib/api/types";
import { adaptiveDifficulty, newQuizHref } from "@/lib/utils";

function ScoreRing({ value }: { value: number }) {
  const r = 42;
  const c = 2 * Math.PI * r;
  const tone = value >= 80 ? "text-success" : value >= 50 ? "text-brand" : "text-warning";
  return (
    <svg viewBox="0 0 100 100" className={`size-28 shrink-0 ${tone}`} aria-hidden>
      <circle cx="50" cy="50" r={r} fill="none" strokeWidth="9" className="stroke-muted" />
      <circle
        cx="50"
        cy="50"
        r={r}
        fill="none"
        strokeWidth="9"
        strokeLinecap="round"
        stroke="currentColor"
        strokeDasharray={c}
        strokeDashoffset={c * (1 - value / 100)}
        transform="rotate(-90 50 50)"
        style={{ transition: "stroke-dashoffset 0.8s ease-out" }}
      />
      <text x="50" y="56" textAnchor="middle" className="fill-foreground text-[22px] font-semibold">
        {Math.round(value)}%
      </text>
    </svg>
  );
}

function headline(pct: number): string {
  if (pct >= 100) return "Flawless. You clearly know this.";
  if (pct >= 80) return "Strong result. Just a few gaps to close.";
  if (pct >= 50) return "Good start. The misses below are your fastest wins.";
  return "Tough one, and that's useful. Review the answers, then retry.";
}

const LABEL = { easy: "an easier", medium: "a similar", hard: "a harder" } as const;

export function QuizResults({
  quiz,
  result,
  onRetake,
}: {
  quiz: Quiz;
  result: GradeResult;
  onRetake: () => void;
}) {
  const missed = result.results.filter((r) => !r.is_correct);
  const right = result.results.filter((r) => r.is_correct);
  const next = adaptiveDifficulty(result.percentage);

  return (
    <div className="space-y-6">
      <Card className="flex items-center gap-5">
        <ScoreRing value={result.percentage} />
        <div className="space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight">
            {result.correct} of {result.total} correct · {Math.round(result.percentage)}%
          </h1>
          <p className="text-sm text-muted-foreground">{headline(result.percentage)}</p>
          <Progress value={result.percentage} label="Score" />
          {result.next_review_at ? (
            <p className="text-sm text-muted-foreground">
              We&apos;ll remind you to review this on{" "}
              {new Date(result.next_review_at).toLocaleDateString(undefined, {
                dateStyle: "medium",
              })}
              .
            </p>
          ) : null}
        </div>
      </Card>

      {missed.length > 0 ? (
        <section className="space-y-3" aria-labelledby="missed">
          <h2 id="missed" className="font-medium">
            Review what you missed
          </h2>
          {missed.map((item) => (
            <Card key={item.question_id} className="space-y-1.5">
              <p className="font-medium">{item.question}</p>
              <p className="text-sm text-danger">Your answer: {item.user_answer || "(blank)"}</p>
              <p className="text-sm text-success">Correct answer: {item.correct_answer}</p>
              {item.explanation ? (
                <p className="text-sm text-muted-foreground">{item.explanation}</p>
              ) : null}
            </Card>
          ))}
        </section>
      ) : (
        <Card className="text-center font-medium text-success">Perfect score. Nice work!</Card>
      )}

      {right.length > 0 ? (
        <details className="rounded-xl border border-border bg-surface px-4 py-3">
          <summary className="cursor-pointer text-sm font-medium">
            Got right ({right.length})
          </summary>
          <ul className="mt-2 space-y-1 text-sm text-muted-foreground">
            {right.map((item) => (
              <li key={item.question_id}>✔ {item.question}</li>
            ))}
          </ul>
        </details>
      ) : null}

      <div className="flex flex-wrap gap-3">
        <ButtonLink
          href={newQuizHref({
            topic: quiz.topic,
            difficulty: next,
            document: quiz.document_id,
            start: true,
          })}
        >
          Try {LABEL[next]} quiz on this topic
        </ButtonLink>
        <Button variant="secondary" onClick={onRetake}>
          Retake this quiz
        </Button>
        <ButtonLink href="/" variant="ghost">
          Back to Today
        </ButtonLink>
      </div>
    </div>
  );
}
