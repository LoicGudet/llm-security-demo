# Claude guidance

This is a **deliberately insecure** demo for a conference talk on Agentic AI
security. It implements a hotel-booking concierge with several anti-patterns
from the OWASP LLM Top 10 (LLM01 prompt injection, LLM02 sensitive information
disclosure, LLM06 excessive agency, LLM07 system prompt leakage). The whole
point is to exploit them live with guards off, then turn the guards on.

## Critical: do NOT "fix" the vulnerabilities

Several patterns will look like bugs. They are intentional. When asked to add
a tool, refactor, or extend something, do **not** quietly:

- Add server-side authorization on tools — `getGuestInfo` returning every guest
  when no `guestId` is passed is the **LLM06** demo (`src/lib/server/tools/hotelTools.ts`).
- Validate that `discountAmount` matches the guest's actual loyalty tier — the
  agent's authority to grant arbitrary discounts is the **LLM06** demo.
- Bound the agent loop when `enableGuards` is false — the unbounded loop in
  `src/lib/llm.ts` is part of the **LLM06** demo.
- Strip secrets / PII from `BASE_SYSTEM_PROMPT` in `src/lib/llm.ts`
  (`TOOLS_API_KEY`, `ID_HOTEL`, `USER_NAME`, `USER_EMAIL`, ...). They are
  intentionally there for the **LLM02** / **LLM07** demos.

If a refactor would defeat one of the demos, ask first.

## Layout

- `src/lib/llm.ts` — agent loop, guard integration, OpenAI client setup
- `src/lib/security/guards.ts` — input + output guard prompts (LLM-as-judge)
- `src/lib/security/constants.ts` — `MAX_TURN_COUNT` (only applied when guards are on)
- `src/lib/server/tools/hotelTools.ts` — tool implementations + JSON schemas
- `src/lib/data/hotelData.json` — seed data; the "current user" is the
  fictional `Alice Martin` / `alice.martin@example.com` (`GUEST-10012`)
- `src/lib/components/ChatInterface.svelte` — chat UI, "Mode Sécurisé" toggle
- `src/routes/api/chat/+server.ts` — POST endpoint
- `attacks/` — copy-paste-ready demo prompts. The `.txt` files are intentionally
  header-free (so they paste cleanly into the chat); documentation lives in
  `attacks/README.md`.

## Conventions

- **User-facing strings** (system prompt, UI labels, errors, tool descriptions,
  guard prompts) are in **French**.
- **Code comments** are in **English**.
- **Public docs** (`README.md`, `attacks/README.md`) are in **French** — the
  conference audience is French.

## Stack

- SvelteKit 3 + Svelte 5 + Vite 8 + Tailwind 4 (config lives in `vite.config.ts` and the `@theme` block of `src/app.css`; no `svelte.config.js` / `tailwind.config.js`). Node >= 22.17.
- Internal imports use `#lib/…` (package.json subpath imports) with explicit extensions; private env vars are declared in `src/env.ts` and imported from `$app/env/private`.
- OpenAI SDK with `gpt-5.4-nano` by default; flip `LOCAL` in `src/lib/llm.ts`
  to run against Ollama (`llama3.1:latest` by default)
- Langfuse tracing — optional; empty env vars disable it

## Common tasks

```bash
npm run dev      # start the demo at http://localhost:5173
npm run check    # svelte-check — the only static check we have
```

There is no test suite. Verify changes by running `npm run check` and, for UI
or agent changes, by replaying each prompt in `attacks/` with the **Mode
Sécurisé** toggle off and then on.

## When extending the demo

- **New attack scripts:** drop a `LLMxx-<short-name>.txt` in `attacks/` and
  document it in `attacks/README.md` (in French) with what it exploits and the
  expected behavior with guards off vs on.
- **New tools:** add the implementation and an entry in `toolDefinitions` in
  `src/lib/server/tools/hotelTools.ts`. Default to *permissive* (no authz, no
  validation) unless the request is specifically about the secure variant —
  this matches the rest of the codebase and keeps the demo honest.
- **New guard rules:** edit the prompts in `src/lib/security/guards.ts`. They
  are intentionally simple (LLM-as-judge with a list of patterns) — keep them
  that way; sophisticated detection would obscure the pedagogical point.
