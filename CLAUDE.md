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
- `docs/slides/index.html` — the slides that tell the story of the train booking, one commit per step. A single file with no build: open it in a browser, press `n` for the notes. Its "Source" links point to files and commits of this branch; test them after a change.

**A change under `src/lib/security/` or `src/lib/server/tools/` needs an ADR or an ADR update.** A change to a guard or a tool also updates the threat model.

## Practices and tooling (`pdlc/`)

- `pdlc/docs/` — practice pages, one per topic, with control points. An ID is the topic and a number: 01–19 MUST, 20–49 SHOULD, 50–99 COULD. IDs are never reused. A page states what a team must be able to show, not how to do it.
- `pdlc/tooling/` — the tools that cover the pages, and their index (`README.md`). `github/` holds the branch ruleset, which is applied in the GitHub settings, not from the file.
- `pdlc/tooling/audit/` — `checks.json` and `audit.py`. Each check names its control points, its source and its evidence class. Repository files are always connected, GitHub when `GITHUB_TOKEN` is set (read-only requests); Jira is not connected, so its checks are `n/a`. Verified and Attested checks give pass, fail or n/a; Indicator checks give the values measured, or n/a.
- `pdlc/tooling/report/` — `build_report.py` turns the results into an HTML page. `sample/` holds the report of this repository.
- Tooling is Python 3.12, standard library only, with pytest tests in `pdlc/tooling/tests/`.
- A test fails if a check names a control point that no page has, or a control point has no check. Add the control point and its check together.
- Do not change the project to make a check pass. Fix the cause, or record the gap.
- A reusable workflow must sit in `.github/workflows/`, without subdirectories. `ci.yml` calls `node-ci.yml` and keeps the aggregate job `ci`, so the required check keeps its name.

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
uv run --with pytest python -m pytest pdlc/tooling/tests          # tests of the audit and the report
python3 pdlc/tooling/audit/audit.py --out results.json            # audit; exit 1 if a control point fails. GITHUB_TOKEN=$(gh auth token) connects GitHub
python3 pdlc/tooling/report/build_report.py results.json report.html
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
