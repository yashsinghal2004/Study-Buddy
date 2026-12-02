import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { QuizRunner } from "@/components/quiz-runner";
import type { Quiz } from "@/lib/api/types";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const quiz: Quiz = {
  id: "qz1",
  topic: "Photosynthesis",
  difficulty: "medium",
  question_type: "mcq",
  document_id: "doc1",
  created_at: "2026-12-01T10:00:00Z",
  questions: [
    {
      id: "a",
      type: "mcq",
      question: "Where does photosynthesis happen?",
      options: ["Chloroplast", "Nucleus"],
    },
    { id: "b", type: "fill_blank", question: "Plants absorb ___ dioxide.", options: null },
  ],
};

const graded = {
  quiz_id: "qz1",
  topic: "photosynthesis",
  correct: 1,
  total: 2,
  percentage: 50,
  next_review_at: "2026-12-04T10:00:00Z",
  results: [
    {
      question_id: "a",
      question: "Where does photosynthesis happen?",
      user_answer: "Chloroplast",
      correct_answer: "Chloroplast",
      is_correct: true,
      explanation: "",
    },
    {
      question_id: "b",
      question: "Plants absorb ___ dioxide.",
      user_answer: "",
      correct_answer: "carbon",
      is_correct: false,
      explanation: "CO2 is carbon dioxide.",
    },
  ],
};

function renderRunner() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <QuizRunner quiz={quiz} />
    </QueryClientProvider>,
  );
}

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  window.scrollTo = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

describe("QuizRunner", () => {
  it("tracks how many questions are answered and warns about blanks", async () => {
    const user = userEvent.setup();
    renderRunner();
    expect(screen.getByText("0 of 2 answered")).toBeInTheDocument();
    await user.click(screen.getByLabelText("Chloroplast"));
    expect(screen.getByText("1 of 2 answered")).toBeInTheDocument();
    expect(screen.getByText(/1 unanswered will be marked wrong/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Answer to question 2"), "carbon");
    expect(screen.getByText("2 of 2 answered")).toBeInTheDocument();
  });

  it("submits the answers and shows missed questions first with the explanation", async () => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify(graded), { status: 200 }));
    const user = userEvent.setup();
    renderRunner();
    await user.click(screen.getByLabelText("Chloroplast"));
    await user.click(screen.getByRole("button", { name: "Submit answers" }));

    expect(await screen.findByText("1 of 2 correct · 50%")).toBeInTheDocument();
    expect(screen.getByText("Review what you missed")).toBeInTheDocument();
    expect(screen.getByText("Correct answer: carbon")).toBeInTheDocument();
    expect(screen.getByText("CO2 is carbon dioxide.")).toBeInTheDocument();

    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/quizzes/qz1/grade");
    expect(JSON.parse(init.body)).toEqual({ answers: { a: "Chloroplast" } });

    // 50% -> "similar" difficulty follow-up, carrying the notes the quiz came from
    const next = screen.getByRole("link", { name: /similar quiz on this topic/ });
    expect(next).toHaveAttribute("href", expect.stringContaining("document=doc1"));
  });

  it("restores answers after a refresh and lets the student retake", async () => {
    sessionStorage.setItem("quiz-answers:qz1", JSON.stringify({ a: "Nucleus" }));
    fetchMock.mockResolvedValue(new Response(JSON.stringify(graded), { status: 200 }));
    const user = userEvent.setup();
    renderRunner();
    await waitFor(() => expect(screen.getByLabelText("Nucleus")).toBeChecked());

    await user.click(screen.getByRole("button", { name: "Submit answers" }));
    await user.click(await screen.findByRole("button", { name: "Retake this quiz" }));
    expect(screen.getByText("0 of 2 answered")).toBeInTheDocument();
  });

  it("shows a readable error and keeps the answers if grading fails", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "x", message: "Grading is unavailable." } }), {
        status: 500,
      }),
    );
    const user = userEvent.setup();
    renderRunner();
    await user.click(screen.getByLabelText("Chloroplast"));
    await user.click(screen.getByRole("button", { name: "Submit answers" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Grading is unavailable.");
    expect(screen.getByLabelText("Chloroplast")).toBeChecked();
  });
});
