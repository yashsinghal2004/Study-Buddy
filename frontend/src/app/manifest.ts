import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Study Buddy",
    short_name: "Study Buddy",
    description: "Practice quizzes built from your own notes, scheduled so you remember them.",
    start_url: "/",
    display: "standalone",
    background_color: "#0b1020",
    theme_color: "#4f46e5",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }],
  };
}
