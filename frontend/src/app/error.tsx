"use client";

import { Button } from "@/components/ui/button";

export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-xl font-semibold">Study Buddy can&apos;t reach its server</h1>
      <p className="text-sm text-muted-foreground">
        This is usually temporary. Your notes and progress are safe.
      </p>
      <Button onClick={reset}>Try again</Button>
    </main>
  );
}
