import { describe, expect, it } from "vitest";

import { SseParser } from "@/lib/api/sse";

describe("SseParser", () => {
  it("parses complete frames", () => {
    const parser = new SseParser();
    const out = parser.push(
      'event: round\ndata: {"round":1}\n\nevent: question\ndata: {"id":"q1"}\n\n',
    );
    expect(out).toEqual([
      { event: "round", data: { round: 1 } },
      { event: "question", data: { id: "q1" } },
    ]);
  });

  it("reassembles a frame split across network chunks", () => {
    const parser = new SseParser();
    expect(parser.push("event: done\nda")).toEqual([]);
    expect(parser.push('ta: {"ok":tr')).toEqual([]);
    expect(parser.push("ue}\n\n")).toEqual([{ event: "done", data: { ok: true } }]);
  });

  it("handles CRLF, comments and unknown fields", () => {
    const out = new SseParser().push(
      ': keep-alive\r\nevent: error\r\nid: 7\r\ndata: {"message":"x"}\r\n\r\n',
    );
    expect(out).toEqual([{ event: "error", data: { message: "x" } }]);
  });

  it("skips malformed JSON without breaking later frames", () => {
    const out = new SseParser().push("event: a\ndata: {oops\n\nevent: b\ndata: 1\n\n");
    expect(out).toEqual([{ event: "b", data: 1 }]);
  });

  it("defaults the event name to message", () => {
    expect(new SseParser().push('data: "hi"\n\n')).toEqual([{ event: "message", data: "hi" }]);
  });
});
