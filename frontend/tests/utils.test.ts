import { describe, expect, it } from "vitest";

import { toApiError } from "@/lib/api/errors";
import { adaptiveDifficulty, describeDue, newQuizHref, timeAgo } from "@/lib/utils";
import { validateUpload } from "@/components/notes-manager";

describe("adaptiveDifficulty", () => {
  it.each([
    [0, "easy"],
    [49.9, "easy"],
    [50, "medium"],
    [84.9, "medium"],
    [85, "hard"],
    [100, "hard"],
  ])("%s%% -> %s", (pct, expected) => {
    expect(adaptiveDifficulty(pct)).toBe(expected);
  });
});

describe("describeDue", () => {
  const now = new Date("2026-12-01T12:00:00Z");
  it("labels past, today and future reviews", () => {
    expect(describeDue("2026-11-30T12:00:00Z", now)).toBe("Due now");
    expect(describeDue("2026-12-01T20:00:00Z", now)).toBe("Due today");
    expect(describeDue("2026-12-02T13:00:00Z", now)).toBe("In 1 day");
    expect(describeDue("2026-12-05T13:00:00Z", now)).toBe("In 4 days");
    expect(describeDue(null, now)).toBe("Not scheduled");
  });
});

describe("timeAgo", () => {
  const now = new Date("2026-12-01T12:00:00Z");
  it("uses the largest sensible unit", () => {
    expect(timeAgo("2026-12-01T11:59:50Z", now)).toBe("just now");
    expect(timeAgo("2026-12-01T11:30:00Z", now)).toBe("30 min ago");
    expect(timeAgo("2026-12-01T09:00:00Z", now)).toBe("3 hours ago");
    expect(timeAgo("2026-11-29T12:00:00Z", now)).toBe("2 days ago");
  });
});

describe("newQuizHref", () => {
  it("builds a query string and omits empty values", () => {
    expect(newQuizHref({})).toBe("/quizzes/new");
    expect(
      newQuizHref({ topic: "SQL joins", difficulty: "hard", document: "d1", start: true }),
    ).toBe("/quizzes/new?topic=SQL+joins&difficulty=hard&document=d1&start=1");
    expect(newQuizHref({ topic: "x", document: null })).toBe("/quizzes/new?topic=x");
  });
});

describe("validateUpload", () => {
  it("accepts supported files and explains rejections", () => {
    expect(validateUpload({ name: "notes.PDF", size: 1000 })).toBeNull();
    expect(validateUpload({ name: "x.docx", size: 1000 })).toMatch(/PDF, TXT or Markdown/);
    expect(validateUpload({ name: "x.txt", size: 11 * 1024 * 1024 })).toMatch(/over 10 MB/);
    expect(validateUpload({ name: "x.txt", size: 0 })).toMatch(/empty/);
  });
});

describe("toApiError", () => {
  it("reads the backend error envelope", async () => {
    const res = new Response(
      JSON.stringify({
        error: { code: "guardrail_violation", message: "Topic rejected.", request_id: "r1" },
      }),
      { status: 422 },
    );
    const error = await toApiError(res);
    expect(error).toMatchObject({
      message: "Topic rejected.",
      status: 422,
      code: "guardrail_violation",
      requestId: "r1",
    });
  });

  it("never leaks raw bodies for unknown failures", async () => {
    const error = await toApiError(new Response("<html>boom</html>", { status: 500 }));
    expect(error.message).toBe("Something went wrong on our side. Please try again.");
    expect(error.isUnauthorized).toBe(false);
    expect((await toApiError(new Response("", { status: 401 }))).isUnauthorized).toBe(true);
  });
});
