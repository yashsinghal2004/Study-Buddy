import type { Metadata } from "next";

import { QuizHistory } from "@/components/quiz-history";

export const metadata: Metadata = { title: "Quizzes" };

export default function QuizzesPage() {
  return <QuizHistory />;
}
