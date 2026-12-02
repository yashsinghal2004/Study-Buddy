import "server-only";

import { BACKEND_API_KEY, BACKEND_URL } from "./config";

interface BackendInit {
  token?: string;
  method?: string;
  json?: unknown;
  signal?: AbortSignal;
}

/** Server-to-server call to the backend (used by server components and route handlers). */
export function backendFetch(path: string, init: BackendInit = {}): Promise<Response> {
  const headers: Record<string, string> = {};
  if (init.token) headers.authorization = `Bearer ${init.token}`;
  if (BACKEND_API_KEY) headers["x-api-key"] = BACKEND_API_KEY;
  if (init.json !== undefined) headers["content-type"] = "application/json";
  return fetch(`${BACKEND_URL}${path}`, {
    method: init.method ?? "GET",
    headers,
    body: init.json !== undefined ? JSON.stringify(init.json) : undefined,
    signal: init.signal ?? AbortSignal.timeout(10_000),
    cache: "no-store",
  });
}
