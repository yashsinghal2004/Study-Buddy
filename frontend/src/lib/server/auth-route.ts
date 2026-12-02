import "server-only";

import { type NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { backendFetch } from "./backend";
import { sessionCookie } from "./config";

const Credentials = z.object({
  email: z.string().trim().email().max(254),
  password: z.string().min(1).max(128),
});

/** Exchange credentials for a token and store it in an httpOnly cookie (never in JS). */
export async function authenticate(req: NextRequest, kind: "login" | "register") {
  const origin = req.headers.get("origin");
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  if (origin && new URL(origin).host !== host) {
    return NextResponse.json(
      { error: { code: "forbidden", message: "Cross-site request blocked." } },
      { status: 403 },
    );
  }
  const parsed = Credentials.safeParse(await req.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { error: { code: "validation_error", message: "Enter a valid email and password." } },
      { status: 422 },
    );
  }

  let upstream: Response;
  try {
    upstream = await backendFetch(`/v1/auth/${kind}`, { method: "POST", json: parsed.data });
  } catch {
    return NextResponse.json(
      {
        error: { code: "upstream_unavailable", message: "The service is temporarily unavailable." },
      },
      { status: 502 },
    );
  }
  if (!upstream.ok) {
    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: { "content-type": "application/json", "cache-control": "no-store" },
    });
  }
  const { access_token, expires_in } = (await upstream.json()) as {
    access_token: string;
    expires_in: number;
  };
  const response = NextResponse.json({ ok: true }, { headers: { "cache-control": "no-store" } });
  response.cookies.set(sessionCookie(access_token, expires_in));
  return response;
}
