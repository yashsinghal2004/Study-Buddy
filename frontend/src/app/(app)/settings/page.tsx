import type { Metadata } from "next";

import { SettingsPanel } from "@/components/settings-panel";
import { getSession } from "@/lib/server/session";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage() {
  const { me } = await getSession();
  return <SettingsPanel email={me?.email ?? null} authEnabled={me?.auth_enabled ?? false} />;
}
