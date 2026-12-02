import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

import type { Difficulty } from "./api/types";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/** Struggling topics get easier questions, comfortable ones harder: keeps practice productive. */
export function adaptiveDifficulty(percentage: number): Difficulty {
  if (percentage < 50) return "easy";
  return percentage < 85 ? "medium" : "hard";
}

/** "Due now", "Due today", "In 3 days" for a next-review timestamp. */
export function describeDue(iso: string | null | undefined, now = new Date()): string {
  if (!iso) return "Not scheduled";
  const days = Math.floor((new Date(iso).getTime() - now.getTime()) / 86_400_000);
  if (days < 0) return "Due now";
  if (days === 0) return "Due today";
  return `In ${days} day${days === 1 ? "" : "s"}`;
}

export function timeAgo(iso: string, now = new Date()): string {
  const minutes = Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

export function newQuizHref(params: {
  topic?: string;
  difficulty?: Difficulty;
  document?: string | null;
  start?: boolean;
}): string {
  const search = new URLSearchParams();
  if (params.topic) search.set("topic", params.topic);
  if (params.difficulty) search.set("difficulty", params.difficulty);
  if (params.document) search.set("document", params.document);
  if (params.start) search.set("start", "1");
  const query = search.toString();
  return query ? `/quizzes/new?${query}` : "/quizzes/new";
}
