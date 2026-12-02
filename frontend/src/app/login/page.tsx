import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { LoginForm } from "@/components/login-form";
import { getSession } from "@/lib/server/session";

export const metadata: Metadata = { title: "Sign in" };

/** Only reachable usefully when the deployment requires accounts. */
function safeNext(next: string | undefined): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const { config, me } = await getSession();
  const { next } = await searchParams;
  if (me) redirect(safeNext(next));
  return (
    <main id="main" className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-6 p-6">
      <div className="space-y-1 text-center">
        <p className="text-4xl" aria-hidden>
          📚
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">Study Buddy</h1>
        <p className="text-sm text-muted-foreground">
          Quizzes from your own notes, scheduled so you remember them.
        </p>
      </div>
      <LoginForm allowRegistration={config.allow_registration} next={safeNext(next)} />
    </main>
  );
}
