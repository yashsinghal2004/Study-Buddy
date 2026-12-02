/** Minimal Server-Sent Events parser (the API only uses `event:` and single-line `data:`). */

export interface SseMessage {
  event: string;
  data: unknown;
}

export class SseParser {
  private buffer = "";

  /** Feed a decoded chunk; returns every complete message it finished. */
  push(chunk: string): SseMessage[] {
    this.buffer += chunk.replace(/\r\n/g, "\n");
    const out: SseMessage[] = [];
    let boundary = this.buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const frame = this.buffer.slice(0, boundary);
      this.buffer = this.buffer.slice(boundary + 2);
      const message = parseFrame(frame);
      if (message) out.push(message);
      boundary = this.buffer.indexOf("\n\n");
    }
    return out;
  }
}

function parseFrame(frame: string): SseMessage | null {
  let event = "message";
  const data: string[] = [];
  for (const line of frame.split("\n")) {
    if (line.startsWith(":")) continue; // comment / keep-alive
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }
  if (data.length === 0) return null;
  try {
    return { event, data: JSON.parse(data.join("\n")) };
  } catch {
    return null; // a malformed frame must not kill the stream
  }
}
