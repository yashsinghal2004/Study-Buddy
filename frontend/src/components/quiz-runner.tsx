"use client";

import { useEffect, useMemo, useState } from "react";

import { QuizResults } from "@/components/quiz-results";
import { Button } from "@/components/ui/button";
import { Card, ErrorNote, Input, Progress } from "@/components/ui/primitives";
import { useGradeQuiz } from "@/lib/api/queries";
import type { GradeResult, Quiz } from "@/lib/api/types";

const storageKey = (quizId: string) => `quiz-answers:${quizId}`;

/** Answers survive a refresh or an accidental navigation (sessionStorage, per quiz). */
function loadAnswers(quizId: string): Record<string, string> {
  try {
    return JSON.parse(sessionStorage.getItem(storageKey(quizId)) ?? "{}") as Record<string, string>;
  } catch {
    return {};
  }
}

export function QuizRunner({ quiz }: { quiz: Quiz }) {
  // Only rendered after the quiz has loaded client-side, so reading sessionStorage here is safe.
  const [answers, setAnswers] = useState<Record<string, string>>(() => loadAnswers(quiz.id));
  const [result, setResult] = useState<GradeResult | null>(null);
  const grade = useGradeQuiz(quiz.id);

  useEffect(() => {
    sessionStorage.setItem(storageKey(quiz.id), JSON.stringify(answers));
  }, [answers, quiz.id]);

  // Shortcut: Ctrl/Cmd+Enter submits from anywhere on the page.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        document.querySelector<HTMLFormElement>("form[data-quiz]")?.requestSubmit();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const answered = useMemo(
    () => quiz.questions.filter((q) => (answers[q.id] ?? "").trim() !== "").length,
    [answers, quiz.questions],
  );
  const total = quiz.questions.length;

  function submit() {
    grade.mutate(answers, {
      onSuccess: (data) => {
        setResult(data);
        window.scrollTo({ top: 0, behavior: "smooth" });
      },
    });
  }

  function retake() {
    setAnswers({});
    setResult(null);
    grade.reset();
  }

  if (result) return <QuizResults quiz={quiz} result={result} onRetake={retake} />;

  return (
    <form
      data-quiz
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="sticky top-14 z-10 -mx-4 space-y-1 bg-background/95 px-4 py-3 backdrop-blur">
        <Progress value={(answered / total) * 100} label="Questions answered" />
        <p className="text-xs text-muted-foreground" aria-live="polite">
          {answered} of {total} answered
        </p>
      </div>

      {quiz.questions.map((question, index) => (
        <Card key={question.id} className="space-y-3">
          <fieldset className="space-y-3">
            <legend className="font-medium">
              {index + 1}. {question.question}
            </legend>
            {question.type === "mcq" && question.options ? (
              <div className="space-y-2">
                {question.options.map((option) => (
                  <label
                    key={option}
                    className="flex cursor-pointer items-center gap-3 rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted has-[:checked]:border-brand has-[:checked]:bg-brand/10"
                  >
                    <input
                      type="radio"
                      name={question.id}
                      value={option}
                      checked={answers[question.id] === option}
                      onChange={() => setAnswers((prev) => ({ ...prev, [question.id]: option }))}
                      className="accent-[var(--brand)]"
                    />
                    {option}
                  </label>
                ))}
              </div>
            ) : (
              <Input
                aria-label={`Answer to question ${index + 1}`}
                value={answers[question.id] ?? ""}
                onChange={(e) => setAnswers((prev) => ({ ...prev, [question.id]: e.target.value }))}
                placeholder="Type your answer"
                autoComplete="off"
              />
            )}
          </fieldset>
        </Card>
      ))}

      {grade.isError ? <ErrorNote message={grade.error.message} /> : null}
      {answered === total ? (
        <p className="text-sm text-success">All answered. Ready when you are.</p>
      ) : answered < total ? (
        <p className="text-sm text-muted-foreground">
          {total - answered} unanswered will be marked wrong.
        </p>
      ) : null}
      <Button type="submit" disabled={grade.isPending}>
        {grade.isPending ? "Checking…" : "Submit answers"}
      </Button>
      <p className="hidden text-xs text-muted-foreground md:block">
        Tip: press Ctrl+Enter (⌘+Enter on Mac) to submit.
      </p>
    </form>
  );
}
