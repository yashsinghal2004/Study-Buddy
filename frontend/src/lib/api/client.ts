/**
 * Browser-side API access. Every call goes to this app's own `/api/*` routes (a thin BFF proxy),
 * which attach the session token from an httpOnly cookie. The browser never sees the token.
 */
import { ApiError, toApiError } from "./errors";
import { SseParser } from "./sse";
import type { GradeResult, Quiz, QuizCreated, QuizRequest } from "./types";

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  json?: unknown;
  body?: FormData;
  signal?: AbortSignal;
}

function redirectToLogin(): void {
  if (typeof window === "undefined" || window.location.pathname.startsWith("/login")) return;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  // A full navigation on purpose: it also discards any client state from the dead session.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign(`/login?next=${next}`);
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", json, body, signal } = options;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      signal,
      credentials: "same-origin",
      headers: json !== undefined ? { "content-type": "application/json" } : undefined,
      body: json !== undefined ? JSON.stringify(json) : body,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError("You appear to be offline. Check your connection and try again.", 0);
  }
  if (!res.ok) {
    const error = await toApiError(res);
    if (error.isUnauthorized) redirectToLogin();
    throw error;
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export type StreamEvent =
  | { type: "round"; round: number }
  | { type: "question"; count: number }
  | { type: "done"; result: QuizCreated };

/** Create a quiz over SSE so the UI can show questions being accepted as they happen. */
export async function streamQuiz(
  request: QuizRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<QuizCreated> {
  let res: Response;
  try {
    res = await fetch("/api/quizzes/stream", {
      method: "POST",
      signal,
      credentials: "same-origin",
      headers: { "content-type": "application/json", accept: "text/event-stream" },
      body: JSON.stringify(request),
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError("You appear to be offline. Check your connection and try again.", 0);
  }
  if (!res.ok || !res.body) {
    const error = await toApiError(res);
    if (error.isUnauthorized) redirectToLogin();
    throw error;
  }

  const parser = new SseParser();
  const decoder = new TextDecoder();
  const reader = res.body.getReader();
  let questions = 0;
  let result: QuizCreated | null = null;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const message of parser.push(decoder.decode(value, { stream: true }))) {
      if (message.event === "round") {
        onEvent({ type: "round", round: (message.data as { round: number }).round });
      } else if (message.event === "question") {
        questions += 1;
        onEvent({ type: "question", count: questions });
      } else if (message.event === "done") {
        result = message.data as QuizCreated;
        onEvent({ type: "done", result });
      } else if (message.event === "error") {
        const data = message.data as { message?: string; code?: string };
        throw new ApiError(data.message ?? "Quiz generation failed.", 422, data.code);
      }
    }
  }
  if (!result) throw new ApiError("The quiz did not finish. Please try again.", 502);
  return result;
}

export const quizApi = {
  get: (id: string, signal?: AbortSignal) => api<Quiz>(`/quizzes/${id}`, { signal }),
  grade: (id: string, answers: Record<string, string>) =>
    api<GradeResult>(`/quizzes/${id}/grade`, { method: "POST", json: { answers } }),
};
