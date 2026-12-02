"use client";

import Link from "next/link";

import { Button, ButtonLink } from "@/components/ui/button";
import {
  Badge,
  Card,
  EmptyState,
  ErrorNote,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";
import { useProgress, useQuizzes } from "@/lib/api/queries";
import { adaptiveDifficulty, describeDue, newQuizHref, timeAgo } from "@/lib/utils";

export function TodayView() {
  const progress = useProgress();
  const quizzes = useQuizzes(3);

  if (progress.isPending) {
    return (
      <div className="space-y-3" aria-busy>
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-24" />
        <Skeleton className="h-24" />
      </div>
    );
  }
  if (progress.isError) {
    return (
      <div className="space-y-3">
        <ErrorNote message={progress.error.message} />
        <Button variant="secondary" onClick={() => progress.refetch()}>
          Try again
        </Button>
      </div>
    );
  }

  const topics = progress.data;
  const due = topics.filter((t) => t.due);

  if (topics.length === 0) {
    return (
      <>
        <PageHeader
          title="Welcome 👋"
          subtitle="Here is how Study Buddy helps you remember more."
        />
        <ol className="mb-6 grid gap-3 sm:grid-cols-3">
          {[
            [
              "1. Add your notes",
              "Upload a PDF, text or Markdown file so questions come from your material.",
            ],
            [
              "2. Take a quiz",
              "Pick a topic. Questions appear within seconds and are checked for quality.",
            ],
            [
              "3. Come back here",
              "We schedule each topic for the moment you are about to forget it.",
            ],
          ].map(([title, body]) => (
            <Card key={title}>
              <h2 className="font-medium">{title}</h2>
              <p className="mt-1 text-sm text-muted-foreground">{body}</p>
            </Card>
          ))}
        </ol>
        <div className="flex gap-3">
          <ButtonLink href="/quizzes/new">Start your first quiz</ButtonLink>
          <ButtonLink href="/notes" variant="secondary">
            Add notes
          </ButtonLink>
        </div>
      </>
    );
  }

  const upcoming = topics
    .filter((t) => !t.due && t.next_review_at)
    .sort((a, b) => String(a.next_review_at).localeCompare(String(b.next_review_at)))[0];

  return (
    <>
      <PageHeader
        title={
          due.length
            ? `${due.length} topic${due.length === 1 ? "" : "s"} to review today`
            : "You're all caught up ✅"
        }
        subtitle={
          due.length
            ? "Reviewing now is the most efficient way to keep these in memory."
            : upcoming
              ? `Next review: ${upcoming.topic} (${describeDue(upcoming.next_review_at).toLowerCase()}).`
              : "Start a new topic whenever you like."
        }
      />

      <dl className="mb-6 grid grid-cols-3 gap-3 text-center">
        {[
          ["Topics tracked", String(topics.length)],
          ["Due now", String(due.length)],
          [
            "Average score",
            `${Math.round(topics.reduce((sum, t) => sum + t.avg_percentage, 0) / topics.length)}%`,
          ],
        ].map(([label, value]) => (
          <Card key={label} className="p-3">
            <dd className="text-2xl font-semibold tracking-tight">{value}</dd>
            <dt className="text-xs text-muted-foreground">{label}</dt>
          </Card>
        ))}
      </dl>

      {due.length > 0 && (
        <ul className="mb-8 space-y-3">
          {due.map((topic) => (
            <li key={topic.topic}>
              <Card className="flex items-center justify-between gap-4">
                <div>
                  <p className="font-medium">{topic.topic}</p>
                  <p className="text-sm text-muted-foreground">
                    Average {Math.round(topic.avg_percentage)}% · {topic.attempts} quiz
                    {topic.attempts === 1 ? "" : "zes"}
                  </p>
                </div>
                <ButtonLink
                  href={newQuizHref({
                    topic: topic.topic,
                    difficulty: adaptiveDifficulty(topic.avg_percentage),
                    document: topic.document_id,
                    start: true,
                  })}
                >
                  Review
                </ButtonLink>
              </Card>
            </li>
          ))}
        </ul>
      )}

      {quizzes.data && quizzes.data.length > 0 && (
        <section aria-labelledby="recent">
          <div className="mb-3 flex items-baseline justify-between">
            <h2 id="recent" className="font-medium">
              Recent quizzes
            </h2>
            <Link href="/quizzes" className="text-sm text-brand hover:underline">
              See all
            </Link>
          </div>
          <ul className="space-y-2">
            {quizzes.data.map((quiz) => (
              <li key={quiz.id}>
                <Link
                  href={`/quizzes/${quiz.id}`}
                  className="flex items-center justify-between rounded-xl border border-border bg-surface px-4 py-3 hover:bg-muted"
                >
                  <span>
                    <span className="font-medium">{quiz.topic}</span>
                    <span className="ml-2 text-sm text-muted-foreground">
                      {timeAgo(quiz.created_at)}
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
        </section>
      )}

      {due.length === 0 && !quizzes.data?.length && (
        <EmptyState
          title="Nothing to review"
          action={<ButtonLink href="/quizzes/new">New quiz</ButtonLink>}
        />
      )}
    </>
  );
}
