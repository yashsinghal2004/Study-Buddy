import "server-only";

/** Server-only settings. None of these are exposed to the browser. */
export const BACKEND_URL = (process.env.BACKEND_URL ?? "http://localhost:8000").replace(/\/$/, "");
export const BACKEND_API_KEY = process.env.BACKEND_API_KEY || undefined;
export const SESSION_COOKIE = "sb_token";

export function sessionCookie(token: string, maxAgeSeconds: number) {
  return {
    name: SESSION_COOKIE,
    value: token,
    httpOnly: true, // JavaScript can never read the token, so XSS cannot steal it
    sameSite: "lax" as const,
    secure: process.env.COOKIE_SECURE === "true", // set true behind HTTPS
    path: "/",
    maxAge: maxAgeSeconds,
  };
}
