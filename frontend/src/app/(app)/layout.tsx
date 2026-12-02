import { redirect } from "next/navigation";

import { AppShell } from "@/components/app-shell";
import { getSession } from "@/lib/server/session";

// Auth gate. Runs on the server before anything renders, so there is no flash of app UI.
export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { me } = await getSession();
  if (!me) redirect("/login");
  return <AppShell>{children}</AppShell>;
}
