"use client";

import { useRef, useState } from "react";

import { Button, ButtonLink } from "@/components/ui/button";
import { Card, EmptyState, ErrorNote, PageHeader, Skeleton } from "@/components/ui/primitives";
import { useDeleteDocument, useDocuments, useUploadDocument } from "@/lib/api/queries";
import { newQuizHref } from "@/lib/utils";

export const MAX_UPLOAD_MB = 10;
const ALLOWED = /\.(pdf|txt|md)$/i;

/** Returns an error message, or null when the file is acceptable. */
export function validateUpload(file: Pick<File, "name" | "size">): string | null {
  if (!ALLOWED.test(file.name)) return "Please choose a PDF, TXT or Markdown file.";
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return `That file is over ${MAX_UPLOAD_MB} MB.`;
  if (file.size === 0) return "That file is empty.";
  return null;
}

export function NotesManager() {
  const documents = useDocuments();
  const upload = useUploadDocument();
  const remove = useDeleteDocument();
  const [message, setMessage] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  function onFile(file: File | undefined) {
    if (!file) return;
    const problem = validateUpload(file);
    if (problem) {
      setMessage(problem);
      return;
    }
    setMessage(null);
    upload.mutate(file, {
      onError: (error) => setMessage(error.message),
      onSettled: () => {
        if (input.current) input.current.value = "";
      },
    });
  }

  return (
    <>
      <PageHeader
        title="Your notes"
        subtitle="Questions can come straight from your material. Files stay private to your account."
      />

      <Card className="mb-6 space-y-3">
        <label htmlFor="file" className="block text-sm font-medium">
          Add a PDF, TXT or Markdown file (up to {MAX_UPLOAD_MB} MB)
        </label>
        <input
          id="file"
          ref={input}
          type="file"
          accept=".pdf,.txt,.md"
          disabled={upload.isPending}
          onChange={(e) => onFile(e.target.files?.[0])}
          className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand file:px-4 file:py-2 file:text-sm file:font-medium file:text-brand-foreground"
        />
        {upload.isPending ? (
          <p role="status" className="text-sm text-muted-foreground">
            Reading your notes…
          </p>
        ) : null}
        {message ? <ErrorNote message={message} /> : null}
      </Card>

      {documents.isPending ? (
        <Skeleton className="h-20" />
      ) : documents.isError ? (
        <ErrorNote message={documents.error.message} />
      ) : documents.data.length === 0 ? (
        <EmptyState title="No notes yet">
          Upload a file above to get quizzes from your own material.
        </EmptyState>
      ) : (
        <ul className="space-y-3">
          {documents.data.map((doc) => (
            <li key={doc.id}>
              <Card className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-medium">{doc.filename}</p>
                  <p className="text-sm text-muted-foreground">{doc.chunks} sections</p>
                </div>
                <div className="flex gap-2">
                  <ButtonLink
                    href={newQuizHref({ document: doc.id })}
                    variant="secondary"
                    aria-label={`Quiz me on ${doc.filename}`}
                  >
                    Quiz me
                  </ButtonLink>
                  {confirming === doc.id ? (
                    <>
                      <Button
                        variant="danger"
                        disabled={remove.isPending}
                        onClick={() =>
                          remove.mutate(doc.id, {
                            onSettled: () => setConfirming(null),
                            onError: (error) => setMessage(error.message),
                          })
                        }
                      >
                        Yes, delete
                      </Button>
                      <Button variant="ghost" onClick={() => setConfirming(null)}>
                        Cancel
                      </Button>
                    </>
                  ) : (
                    <Button
                      variant="ghost"
                      aria-label={`Delete ${doc.filename}`}
                      onClick={() => setConfirming(doc.id)}
                    >
                      Delete
                    </Button>
                  )}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
