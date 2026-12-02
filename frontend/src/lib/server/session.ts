import "server-only";

import { cookies } from "next/headers";

import type { Me, PublicConfig } from "@/lib/api/types";

import { backendFetch } from "./backend";
import { SESSION_COOKIE } from "./config";

export interface Session {
  config: PublicConfig;
  /** null when the deployment needs an account and nobody is signed in. */
  me: Me | null;
}

/** Resolve the deployment mode and the current user. Throws if the backend is unreachable. */
export async function getSession(): Promise<Session> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const configRes = await backendFetch("/v1/config");
  if (!configRes.ok) throw new Error(`Backend config failed: ${configRes.status}`);
  const config = (await configRes.json()) as PublicConfig;

  if (config.auth_enabled && !token) return { config, me: null };
  const meRes = await backendFetch("/v1/me", { token });
  if (meRes.status === 401) return { config, me: null };
  if (!meRes.ok) throw new Error(`Backend /me failed: ${meRes.status}`);
  return { config, me: (await meRes.json()) as Me };
}
