import type { NextRequest } from "next/server";

import { proxyRequest } from "@/lib/server/proxy";

// Long enough for a streamed quiz generation; the proxy forwards bytes as they arrive.
export const maxDuration = 120;
export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ path: string[] }> };

async function handle(req: NextRequest, { params }: Ctx) {
  return proxyRequest(req, (await params).path);
}

export { handle as GET, handle as POST, handle as DELETE };
