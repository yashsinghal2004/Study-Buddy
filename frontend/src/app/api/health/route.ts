import { NextResponse } from "next/server";

// Liveness for the container/orchestrator. Deliberately does not call the backend.
export const dynamic = "force-dynamic";

export function GET() {
  return NextResponse.json({ status: "ok" });
}
