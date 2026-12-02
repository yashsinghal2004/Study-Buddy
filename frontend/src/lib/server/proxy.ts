import "server-only";

import { type NextRequest, NextResponse } from "next/server";

import { BACKEND_API_KEY, BACKEND_URL, SESSION_COOKIE } from "./config";

const SAFE_SEGMENT = /^[A-Za-z0-9_-]+$/;
const BLOCKED = new Set(["auth/login", "auth/register"]); // these have their own cookie-setting routes
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const FORWARD_RESPONSE_HEADERS = ["content-type", "x-request-id", "x-accel-buffering"];

function problem(status: number, code: string, message: string): NextResponse {
  return NextResponse.json({ error: { code, message, request_id: "" } }, { status });
}

/** A cross-site form post could carry the cookie; reject mutations whose Origin is not us. */
function sameOrigin(req: NextRequest): boolean {
  const origin = req.headers.get("origin");
  if (!origin) return true; // non-browser client; cookies cannot be attached cross-site without Origin
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

/**
 * Forward `/api/<path>` to the backend's `/v1/<path>`, adding the bearer token from the httpOnly
 * session cookie. Request and response bodies are streamed, which keeps SSE and uploads working.
 */
export async function proxyRequest(req: NextRequest, segments: string[]): Promise<Response> {
  if (segments.length === 0 || !segments.every((s) => SAFE_SEGMENT.test(s))) {
    return problem(404, "not_found", "Not found.");
  }
  if (BLOCKED.has(segments.join("/"))) return problem(404, "not_found", "Not found.");
  if (!SAFE_METHODS.has(req.method) && !sameOrigin(req)) {
    return problem(403, "forbidden", "Cross-site request blocked.");
  }

  const headers = new Headers();
  for (const name of ["content-type", "accept"]) {
    const value = req.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("x-request-id", req.headers.get("x-request-id") ?? crypto.randomUUID().slice(0, 16));
  const token = req.cookies.get(SESSION_COOKIE)?.value;
  if (token) headers.set("authorization", `Bearer ${token}`);
  if (BACKEND_API_KEY) headers.set("x-api-key", BACKEND_API_KEY);

  const hasBody = !SAFE_METHODS.has(req.method);
  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND_URL}/v1/${segments.join("/")}${req.nextUrl.search}`, {
      method: req.method,
      headers,
      body: hasBody ? req.body : undefined,
      // @ts-expect-error `duplex` is required by Node's fetch to stream a request body
      duplex: hasBody ? "half" : undefined,
      cache: "no-store",
      signal: req.signal,
    });
  } catch {
    return problem(502, "upstream_unavailable", "The service is temporarily unavailable.");
  }

  const responseHeaders = new Headers({ "cache-control": "no-store" });
  for (const name of FORWARD_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  const response = new NextResponse(upstream.status === 204 ? null : upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
  if (upstream.status === 401 && token) response.cookies.delete(SESSION_COOKIE); // expired/revoked
  return response;
}
