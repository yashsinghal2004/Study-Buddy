import type { NextRequest } from "next/server";

import { authenticate } from "@/lib/server/auth-route";

export const POST = (req: NextRequest) => authenticate(req, "register");
