import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { proxyRequest } from "@/lib/server/proxy";

const fetchMock = vi.fn();

interface Options {
  cookie?: string;
  origin?: string;
  headers?: Record<string, string>;
  method?: string;
}

function request(path: string, { cookie, origin, headers: extra, method }: Options = {}) {
  const headers = new Headers(extra);
  headers.set("host", "app.example.com");
  if (cookie) headers.set("cookie", cookie);
  if (origin) headers.set("origin", origin);
  return new NextRequest(`https://app.example.com/api/${path}`, { method, headers });
}

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockResolvedValue(
    new Response(JSON.stringify([]), {
      status: 200,
      headers: { "content-type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("BFF proxy", () => {
  it("maps /api/<path> to the backend /v1/<path> and attaches the cookie token as a bearer", async () => {
    const res = await proxyRequest(request("quizzes?limit=3", { cookie: "sb_token=abc123" }), [
      "quizzes",
    ]);
    expect(res.status).toBe(200);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("http://localhost:8000/v1/quizzes?limit=3");
    expect(new Headers(init.headers).get("authorization")).toBe("Bearer abc123");
  });

  it("does not trust an Authorization header sent by the browser", async () => {
    await proxyRequest(request("progress", { headers: { authorization: "Bearer attacker" } }), [
      "progress",
    ]);
    expect(new Headers(fetchMock.mock.calls[0]![1].headers).get("authorization")).toBeNull();
  });

  it.each([[["..", "admin"]], [["quizzes", "a/b"]], [["quizzes", "%2e%2e"]], [[]]])(
    "rejects unsafe path %j",
    async (segments) => {
      const res = await proxyRequest(request("x"), segments);
      expect(res.status).toBe(404);
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );

  it("never proxies the credential endpoints (they have cookie-setting routes of their own)", async () => {
    for (const segments of [
      ["auth", "login"],
      ["auth", "register"],
    ]) {
      const res = await proxyRequest(request("x", { method: "POST" }), segments);
      expect(res.status).toBe(404);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("blocks cross-site mutations but allows same-origin ones and reads", async () => {
    const cross = await proxyRequest(
      request("account/delete", {
        method: "POST",
        origin: "https://evil.example",
        cookie: "sb_token=t",
      }),
      ["account", "delete"],
    );
    expect(cross.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();

    const same = await proxyRequest(
      request("documents/d1", {
        method: "DELETE",
        origin: "https://app.example.com",
        cookie: "sb_token=t",
      }),
      ["documents", "d1"],
    );
    expect(same.status).toBe(200);
    const read = await proxyRequest(request("documents", { origin: "https://evil.example" }), [
      "documents",
    ]);
    expect(read.status).toBe(200);
  });

  it("clears the session cookie when the backend says the token is no longer valid", async () => {
    fetchMock.mockResolvedValue(new Response("{}", { status: 401 }));
    const res = await proxyRequest(request("progress", { cookie: "sb_token=stale" }), ["progress"]);
    expect(res.status).toBe(401);
    expect(res.headers.get("set-cookie")).toMatch(/sb_token=;/);
  });

  it("returns a clean 502 envelope if the backend is down", async () => {
    fetchMock.mockRejectedValue(new TypeError("fetch failed"));
    const res = await proxyRequest(request("progress"), ["progress"]);
    expect(res.status).toBe(502);
    expect((await res.json()).error.code).toBe("upstream_unavailable");
  });

  it("passes no-store and 204 responses through untouched", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    const res = await proxyRequest(request("documents/d1", { method: "DELETE" }), [
      "documents",
      "d1",
    ]);
    expect(res.status).toBe(204);
    expect(res.headers.get("cache-control")).toBe("no-store");
  });
});
