"use client";

import Link from "next/link";

import { Button, ButtonLink } from "@/components/ui/button";
import { Badge, EmptyState, ErrorNote, PageHeader, Skeleton } from "@/components/ui/primitives";
import { useQuizzes } from "@/lib/api/queries";
import { timeAgo } from "@/lib/utils";

export function QuizHistory() {
  const quizzes = useQuizzes(50);

  return (
    <>
      <PageHeader title="Quizzes" subtitle="Everything you have generated, newest first." />
      {quizzes.isPending ? (
        <div className="space-y-2" aria-busy>
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-16" />
          ))}
        </div>
      ) : quizzes.isError ? (
        <div className="space-y-3">
          <ErrorNote message={quizzes.error.message} />
          <Button variant="secondary" onClick={() => quizzes.refetch()}>
            Try again
          </Button>
        </div>
      ) : quizzes.data.length === 0 ? (
        <EmptyState
          title="No quizzes yet"
          action={<ButtonLink href="/quizzes/new">Start your first quiz</ButtonLink>}
        >
          Quizzes you create show up here so you can retake them any time.
        </EmptyState>
      ) : (
        <ul className="space-y-2">
          {quizzes.data.map((quiz) => (
            <li key={quiz.id}>
              <Link
                href={`/quizzes/${quiz.id}`}
                className="flex items-center justify-between gap-3 rounded-xl border border-border bg-surface px-4 py-3 hover:bg-muted"
              >
                <span className="min-w-0">
                  <span className="block truncate font-medium">{quiz.topic}</span>
                  <span className="text-sm text-muted-foreground">
                    {quiz.num_questions} questions · {quiz.difficulty} · {timeAgo(quiz.created_at)}
                    {quiz.attempts > 1 ? ` · taken ${quiz.attempts}×` : ""}
                  </span>
                </span>
                {quiz.last_percentage != null ? (
                  <Badge tone={quiz.last_percentage >= 70 ? "good" : "due"}>
                    {Math.round(quiz.last_percentage)}%
                  </Badge>
                ) : (
                  <Badge>Not taken</Badge>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
