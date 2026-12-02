"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, ErrorNote, Field, Input } from "@/components/ui/primitives";
import { toApiError } from "@/lib/api/errors";

type Mode = "login" | "register";

export function LoginForm({
  allowRegistration,
  next,
}: {
  allowRegistration: boolean;
  next: string;
}) {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email") ?? "").trim();
    const password = String(form.get("password") ?? "");
    if (mode === "register" && password.length < 10) {
      setError("Use a password with at least 10 characters.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      const res = await fetch(`/api/auth/${mode}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) throw await toApiError(res);
      router.replace(next);
      router.refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Something went wrong.");
      setPending(false);
    }
  }

  return (
    <Card className="space-y-4">
      {allowRegistration ? (
        <div
          role="tablist"
          aria-label="Account"
          className="grid grid-cols-2 rounded-lg bg-muted p-1 text-sm"
        >
          {(["login", "register"] as const).map((value) => (
            <button
              key={value}
              role="tab"
              type="button"
              aria-selected={mode === value}
              onClick={() => {
                setMode(value);
                setError(null);
              }}
              className={`rounded-md py-1.5 font-medium ${mode === value ? "bg-surface shadow-sm" : "text-muted-foreground"}`}
            >
              {value === "login" ? "Log in" : "Create account"}
            </button>
          ))}
        </div>
      ) : null}

      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <Field label="Email" htmlFor="email">
          <Input id="email" name="email" type="email" autoComplete="email" required autoFocus />
        </Field>
        <Field
          label="Password"
          htmlFor="password"
          hint={mode === "register" ? "At least 10 characters." : undefined}
        >
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            required
          />
        </Field>
        {error ? <ErrorNote message={error} /> : null}
        <Button type="submit" className="w-full" disabled={pending}>
          {pending ? "One moment…" : mode === "login" ? "Log in" : "Create account"}
        </Button>
      </form>
    </Card>
  );
}
