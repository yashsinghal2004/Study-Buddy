import type { Metadata } from "next";
import { Suspense } from "react";

import { NewQuizForm } from "@/components/new-quiz-form";
import { PageHeader } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "New quiz" };

export default function NewQuizPage() {
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader title="New quiz" subtitle="Pick a topic. Questions appear in a few seconds." />
      <Suspense>
        <NewQuizForm />
      </Suspense>
    </div>
  );
}
