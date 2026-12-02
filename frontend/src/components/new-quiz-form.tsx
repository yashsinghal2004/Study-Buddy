"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, ErrorNote, Field, Input, Select } from "@/components/ui/primitives";
import { streamQuiz } from "@/lib/api/client";
import { useDocuments, primeQuiz } from "@/lib/api/queries";
import type { Difficulty, QuestionType, QuizRequest } from "@/lib/api/types";

const DIFFICULTIES: Difficulty[] = ["easy", "medium", "hard"];

function asDifficulty(value: string | null): Difficulty {
  return DIFFICULTIES.includes(value as Difficulty) ? (value as Difficulty) : "medium";
}

export function NewQuizForm() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const params = useSearchParams();
  const documents = useDocuments();

  const [topic, setTopic] = useState(params.get("topic") ?? "");
  const [documentId, setDocumentId] = useState(params.get("document") ?? "");
  const [difficulty, setDifficulty] = useState<Difficulty>(asDifficulty(params.get("difficulty")));
  const [questionType, setQuestionType] = useState<QuestionType>("mcq");
  const [count, setCount] = useState(5);

  const [generating, setGenerating] = useState(false);
  const [ready, setReady] = useState(0);
  const [improving, setImproving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  async function generate(request: QuizRequest) {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setGenerating(true);
    setError(null);
    setReady(0);
    setImproving(false);
    try {
      const result = await streamQuiz(
        request,
        (event) => {
          if (event.type === "question") setReady(event.count);
          if (event.type === "round" && event.round > 1) setImproving(true);
        },
        controller.signal,
      );
      primeQuiz(queryClient, result.quiz);
      router.push(`/quizzes/${result.quiz.id}`);
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") return;
      setError(cause instanceof Error ? cause.message : "Something went wrong.");
      setGenerating(false);
    }
  }

  function buildRequest(): QuizRequest {
    return {
      topic: topic.trim(),
      difficulty,
      question_type: questionType,
      num_questions: count,
      document_id: documentId || null,
    };
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (topic.trim().length < 2) {
      setError("Enter a topic (at least 2 characters).");
      return;
    }
    void generate(buildRequest());
  }

  // "Review" links from the Today screen carry ?start=1 so the quiz begins immediately.
  const autostarted = useRef(false);
  useEffect(() => {
    if (params.get("start") === "1" && topic.trim().length >= 2 && !autostarted.current) {
      autostarted.current = true;
      void generate(buildRequest());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => () => abort.current?.abort(), []);

  if (generating) {
    return (
      <Card className="space-y-4 text-center" aria-live="polite">
        <div
          className="mx-auto size-8 animate-spin rounded-full border-2 border-muted border-t-brand"
          aria-hidden
        />
        <h2 className="font-medium">Writing your questions…</h2>
        <p className="text-sm text-muted-foreground">
          {ready > 0 ? `${ready} of ${count} ready` : "Finding the best material"}
          {improving ? " · improving a few weak ones" : ""}
        </p>
        <Button
          variant="secondary"
          onClick={() => {
            abort.current?.abort();
            setGenerating(false);
          }}
        >
          Cancel
        </Button>
      </Card>
    );
  }

  return (
    <Card>
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        <Field label="What do you want to practise?" htmlFor="topic">
          <Input
            id="topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Photosynthesis, TCP handshake, SQL joins"
            maxLength={200}
            autoFocus
          />
        </Field>

        <Field
          label="Source"
          htmlFor="source"
          hint="Pick one of your notes and questions come only from it."
        >
          <Select id="source" value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
            <option value="">General knowledge</option>
            {documents.data?.map((doc) => (
              <option key={doc.id} value={doc.id}>
                My notes: {doc.filename}
              </option>
            ))}
          </Select>
        </Field>

        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Difficulty" htmlFor="difficulty">
            <Select
              id="difficulty"
              value={difficulty}
              onChange={(e) => setDifficulty(asDifficulty(e.target.value))}
            >
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </Select>
          </Field>
          <Field label="Question type" htmlFor="qtype">
            <Select
              id="qtype"
              value={questionType}
              onChange={(e) => setQuestionType(e.target.value as QuestionType)}
            >
              <option value="mcq">Multiple choice</option>
              <option value="fill_blank">Fill in the blank</option>
            </Select>
          </Field>
          <Field label="Questions" htmlFor="count">
            <Input
              id="count"
              type="number"
              min={1}
              max={10}
              value={count}
              onChange={(e) => setCount(Math.min(10, Math.max(1, Number(e.target.value) || 1)))}
            />
          </Field>
        </div>

        {error ? <ErrorNote message={error} /> : null}
        <Button type="submit" className="w-full sm:w-auto">
          Start quiz
        </Button>
      </form>
    </Card>
  );
}
