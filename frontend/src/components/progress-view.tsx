"use client";

import { ButtonLink } from "@/components/ui/button";
import {
  Badge,
  Card,
  EmptyState,
  ErrorNote,
  PageHeader,
  Progress,
  Skeleton,
} from "@/components/ui/primitives";
import { useProgress } from "@/lib/api/queries";
import { adaptiveDifficulty, describeDue, newQuizHref } from "@/lib/utils";

export function ProgressView() {
  const progress = useProgress();

  return (
    <>
      <PageHeader title="Progress" subtitle="Average score per topic and when each is due again." />
      {progress.isPending ? (
        <Skeleton className="h-40" />
      ) : progress.isError ? (
        <ErrorNote message={progress.error.message} />
      ) : progress.data.length === 0 ? (
        <EmptyState
          title="Nothing to show yet"
          action={<ButtonLink href="/quizzes/new">Take a quiz</ButtonLink>}
        >
          Finish a quiz and your progress shows up here.
        </EmptyState>
      ) : (
        <ul className="space-y-3">
          {progress.data.map((topic) => (
            <li key={topic.topic}>
              <Card className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium">{topic.topic}</p>
                  <div className="flex items-center gap-3">
                    <Badge tone={topic.due ? "due" : "neutral"}>
                      {describeDue(topic.next_review_at)}
                    </Badge>
                    <ButtonLink
                      variant="secondary"
                      href={newQuizHref({
                        topic: topic.topic,
                        difficulty: adaptiveDifficulty(topic.avg_percentage),
                        document: topic.document_id,
                        start: true,
                      })}
                    >
                      Practise
                    </ButtonLink>
                  </div>
                </div>
                <Progress value={topic.avg_percentage} label={`${topic.topic} average score`} />
                <p className="text-sm text-muted-foreground">
                  {Math.round(topic.avg_percentage)}% average over {topic.attempts} quiz
                  {topic.attempts === 1 ? "" : "zes"}
                </p>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
