# Study Buddy web

Next.js 16 (App Router, React 19, TypeScript strict, Tailwind 4, TanStack Query). The overview is in the
[root README](../README.md).

```bash
npm ci
cp .env.example .env.local     # BACKEND_URL=http://localhost:8000
npm run dev                    # http://localhost:3000
npm run lint && npm run typecheck && npm test && npm run build
npm run gen:api                # regenerate src/lib/api/schema.d.ts from ../backend/openapi.json
```

```
src/
  app/
    (app)/            authenticated screens: Today, quizzes (history, new, [id]), notes, progress, settings
      layout.tsx      server-side auth gate (redirects to /login before anything renders)
    login/            sign in / create account
    api/
      [...path]/      streaming proxy to the backend's /v1/* (adds the bearer token from the cookie)
      auth/           login, register, logout: set and clear the httpOnly session cookie
      health/         container liveness
  components/         screens and UI primitives (ui/)
  lib/
    api/              typed client, SSE parser, query hooks, generated schema.d.ts
    server/           server-only: backend fetch, session, proxy, cookie config
    utils.ts          adaptive difficulty, due-date wording, links
tests/                vitest: SSE parser, proxy security, helpers, quiz runner
```

Rules of thumb: the browser only calls `/api/*` on this origin; nothing server-only is imported by a client
component (`server-only` enforces it); the token is never readable from JavaScript.
