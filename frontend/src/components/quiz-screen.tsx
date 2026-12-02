"use client";

import { QuizRunner } from "@/components/quiz-runner";
import { Button, ButtonLink } from "@/components/ui/button";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/primitives";
import { ApiError } from "@/lib/api/errors";
import { useQuiz } from "@/lib/api/queries";

export function QuizScreen({ id }: { id: string }) {
  const quiz = useQuiz(id);

  if (quiz.isPending) {
    return (
      <div className="space-y-3" aria-busy>
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-32" />
        <Skeleton className="h-32" />
      </div>
    );
  }
  if (quiz.isError) {
    const missing = quiz.error instanceof ApiError && quiz.error.status === 404;
    return (
      <EmptyState
        title={missing ? "Quiz not found" : "Couldn't load this quiz"}
        action={
          missing ? (
            <ButtonLink href="/quizzes/new">Start a new quiz</ButtonLink>
          ) : (
            <Button onClick={() => quiz.refetch()}>Try again</Button>
          )
        }
      >
        {missing
          ? "It may have been deleted, or it belongs to another account."
          : quiz.error.message}
      </EmptyState>
    );
  }

  const data = quiz.data;
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title={data.topic}
        subtitle={`${data.difficulty} · ${data.questions.length} questions${data.document_id ? " · from your notes" : ""}`}
      />
      <QuizRunner key={data.id} quiz={data} />
    </div>
  );
}
