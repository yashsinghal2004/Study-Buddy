"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, ErrorNote, Field, Input, PageHeader } from "@/components/ui/primitives";
import { api } from "@/lib/api/client";

async function signOut(router: ReturnType<typeof useRouter>) {
  await fetch("/api/auth/logout", { method: "POST" });
  router.replace("/login");
  router.refresh();
}

export function SettingsPanel({
  email,
  authEnabled,
}: {
  email: string | null;
  authEnabled: boolean;
}) {
  const router = useRouter();
  const [status, setStatus] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  if (!authEnabled) {
    return (
      <>
        <PageHeader title="Settings" />
        <Card>
          <p className="text-sm text-muted-foreground">
            This deployment runs in single-user mode, so there is no account to manage.
          </p>
        </Card>
      </>
    );
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const next = String(form.get("new"));
    if (next.length < 10) {
      setStatus({ kind: "error", text: "Use a new password with at least 10 characters." });
      return;
    }
    try {
      await api<void>("/auth/password", {
        method: "POST",
        json: { current_password: String(form.get("current")), new_password: next },
      });
      event.currentTarget.reset();
      setStatus({ kind: "ok", text: "Password changed." });
    } catch (error) {
      setStatus({ kind: "error", text: error instanceof Error ? error.message : "Failed." });
    }
  }

  async function deleteAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password"));
    try {
      await api<void>("/account/delete", { method: "POST", json: { password } });
      await signOut(router);
    } catch (error) {
      setStatus({ kind: "error", text: error instanceof Error ? error.message : "Failed." });
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-6">
      <PageHeader title="Settings" subtitle={email ? `Signed in as ${email}` : undefined} />

      {status ? (
        status.kind === "error" ? (
          <ErrorNote message={status.text} />
        ) : (
          <p role="status" className="rounded-lg bg-success/10 px-3 py-2 text-sm text-success">
            {status.text}
          </p>
        )
      ) : null}

      <Card className="space-y-4">
        <h2 className="font-medium">Change password</h2>
        <form onSubmit={changePassword} className="space-y-3">
          <Field label="Current password" htmlFor="current">
            <Input
              id="current"
              name="current"
              type="password"
              autoComplete="current-password"
              required
            />
          </Field>
          <Field label="New password" htmlFor="new" hint="At least 10 characters.">
            <Input id="new" name="new" type="password" autoComplete="new-password" required />
          </Field>
          <Button type="submit">Update password</Button>
        </form>
      </Card>

      <Card className="flex items-center justify-between gap-3">
        <div>
          <h2 className="font-medium">Sign out</h2>
          <p className="text-sm text-muted-foreground">End this session on this device.</p>
        </div>
        <Button variant="secondary" onClick={() => signOut(router)}>
          Sign out
        </Button>
      </Card>

      <Card className="space-y-3 border-danger/40">
        <h2 className="font-medium text-danger">Delete account</h2>
        <p className="text-sm text-muted-foreground">
          Permanently erases your notes, quizzes and progress. This cannot be undone.
        </p>
        {confirmingDelete ? (
          <form onSubmit={deleteAccount} className="space-y-3">
            <Field label="Confirm with your password" htmlFor="delete-password">
              <Input
                id="delete-password"
                name="password"
                type="password"
                autoComplete="current-password"
                required
              />
            </Field>
            <div className="flex gap-2">
              <Button type="submit" variant="danger">
                Delete everything
              </Button>
              <Button type="button" variant="ghost" onClick={() => setConfirmingDelete(false)}>
                Cancel
              </Button>
            </div>
          </form>
        ) : (
          <Button variant="danger" onClick={() => setConfirmingDelete(true)}>
            Delete my account
          </Button>
        )}
      </Card>
    </div>
  );
}
