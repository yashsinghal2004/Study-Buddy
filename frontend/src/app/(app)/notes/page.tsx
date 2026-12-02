import type { Metadata } from "next";

import { NotesManager } from "@/components/notes-manager";

export const metadata: Metadata = { title: "Notes" };

export default function NotesPage() {
  return <NotesManager />;
}
