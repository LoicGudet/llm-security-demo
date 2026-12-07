# Claude guidance

A hotel-booking concierge chat for the fictional **Cheval Bleu** hotel in
Courchevel. An LLM agent uses tools to search rooms, quote prices, and make or
cancel reservations. Guardrails are **always on** — there is no switch to
disable them, and none should be added.

## Security invariants — keep these when changing code

- **Guards run on every request:** input guard before the agent, output guard
  on the final answer (`src/lib/llm.ts`, verdict logic in `src/lib/security/runGuard.ts`). A verdict that isn't an explicit
  `APPROUVÉ` is a rejection (fail closed).
- **Authorization lives in the tools, not the prompt:** guest-scoped tools take
  the guest id from `executeTool(..., guestId)`, which the server gets from
  `getCurrentGuest()`. Never add a `guestId` (or similar identity) parameter to
  a tool schema, and never add a "list all" mode.
- **The model never sets prices or discounts:** `makeReservation` derives the
  discount from the guest's loyalty tier.
- **No secrets in the system prompt.** It is rebuilt per request in
  `buildSystemPrompt()`.
- **The agent loop is bounded** by `MAX_TURN_COUNT`.
- **Client history is untrusted:** `sanitizeHistory()` in the chat endpoint
  keeps only user/assistant text. Raw tool results are never sent to the browser
  (they would bypass the output guard).

## Layout

- `src/lib/llm.ts` — agent loop, guards, system prompt, OpenAI client setup
- `src/lib/security/guards.ts` — input + output guard prompts (LLM-as-judge)
- `src/lib/security/constants.ts` — `MAX_TURN_COUNT`
- `src/lib/security/rateLimit.ts` — per-IP in-memory rate limit
- `src/lib/server/session.ts` — current guest (no auth yet: always `GUEST-10012`)
- `src/lib/server/tools/hotelTools.ts` — tool implementations + JSON schemas
- `src/lib/server/tools/trainTools.ts` — train tools (mock rail provider, ADR-0003)
- `src/lib/data/hotelData.json`, `src/lib/data/trainData.json` — seed data
- `src/lib/components/ChatInterface.svelte` — chat UI
- `src/routes/api/chat/+server.ts` — POST endpoint

## Design records and threat model

- `docs/architecture.md` — components, data flow, trust boundaries
- `docs/adr/` — architecture decision records (ADR-0001 authorization in tools, ADR-0002 guards always on, ADR-0003 train booking)
- `docs/security/threat-model.md` — assets, threats, high-risk paths, residual risks
- `docs/features/` — stories with acceptance criteria and refusal cases

**A change under `src/lib/security/` or `src/lib/server/tools/` needs an ADR or an ADR update.** A change to a guard or a tool also updates the threat model.

## Claude Code hooks

Configured in `.claude/settings.json`, scripts in `scripts/hooks/`. They run on every action, whatever the prompt.

- `check-invariants` (PreToolUse, Edit|Write): blocks an edit that puts an identity (`guestId`, `customerId`, `userId`, `email`) or price (`price`, `fare`, `amount`, `discount`, `total`) parameter in a tool schema. Same check as `node scripts/check-invariants.mjs`, which CI runs.
- `guard-change` (PreToolUse, Edit|Write): asks for confirmation on edits under `src/lib/security/`.
- `typecheck` (PostToolUse): runs `npm run check`; errors are sent back.
- `tests-pass` (Stop): runs `npx vitest run` when Vitest is installed; the turn cannot end while tests fail.
- `permissions.deny` blocks reading `.env` files.

## Conventions

- **User-facing strings** (system prompt, UI labels, errors, tool descriptions,
  guard prompts) are in **French**.
- **Code comments** are in **English**.
- **Public docs** (`README.md`) are in **French**.

## Stack

- SvelteKit 3 + Svelte 5 + Vite 8 + Tailwind 4 (config lives in `vite.config.ts` and the `@theme` block of `src/app.css`; no `svelte.config.js` / `tailwind.config.js`). Node >= 22.17.
- Internal imports use `#lib/…` (package.json subpath imports) with explicit extensions; private env vars are declared in `src/env.ts` and imported from `$app/env/private`.
- OpenAI SDK with `gpt-5.4-nano` by default; flip `LOCAL` in `src/lib/llm.ts`
  to run against Ollama (`llama3.1:latest` by default)
- Langfuse tracing — optional; empty env vars disable it

## Common tasks

```bash
npm run dev      # start the app at http://localhost:5173
npm run check    # svelte-check
npm test         # Vitest: tools, invariant script, hooks, guard logic (mocked judge)
node scripts/check-invariants.mjs   # tool-schema invariants, also run in CI
node scripts/guard-eval.mjs         # manual: adversarial prompts against the real guard (needs OPENAI_API_KEY)
```

`npm run build` needs the private env variables set (empty values are accepted).
Tests need no API key. Verify agent changes also by chatting through a normal
booking flow in the UI.

## When extending

- **New tools:** add the implementation and an entry in `toolDefinitions` in
  `src/lib/server/tools/hotelTools.ts`. Scope anything guest-related to the
  `guestId` passed by `executeTool`, and validate inputs server-side.
- **New guard rules:** edit the prompts in `src/lib/security/guards.ts`; keep
  the `APPROUVÉ` / `REJETÉ : <raison>` answer contract.
