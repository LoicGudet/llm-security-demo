# Threat model

## Assets

- Guest personal data: name, email, phone, loyalty tier and points.
- Reservations of each guest.
- Prices and the loyalty discount.
- The model provider API key and the Langfuse keys.
- The system prompt and the tool schemas (not secret, but internal).

## Trust boundaries

See [architecture](../architecture.md#trust-boundaries). Untrusted: the browser request, the client history, the user text, and the arguments the model produces. Trusted: the server session, the seed data, the tool code.

## Threats

| Threat | Mitigation | Where enforced |
| --- | --- | --- |
| A guest reads or changes another guest's data through the model | No identity parameter in tool schemas; guest id from the session; foreign reservations reported as not found | `executeTool` and tools in `src/lib/server/tools/hotelTools.ts`; ADR-0001 |
| The model or the user sets a price or discount | Prices and discounts computed by the server from the room and the real loyalty tier | `makeReservation` |
| Prompt injection or impersonation in the user message | Input guard, fail closed | `USER_QUESTION_GUARD_PROMPT`, `runGuard` |
| Leak of the system prompt, secrets or other guests' data in an answer | Output guard, no secrets in the prompt | `GENERATED_ANSWER_GUARD_PROMPT`, `buildSystemPrompt` |
| Forged `system` or `tool` messages in the client history | History reduced to user/assistant text, last 10 messages | `sanitizeHistory` in `src/routes/api/chat/+server.ts` |
| Raw tool results sent to the browser, bypassing the output guard | Only the final text is returned | `src/lib/llm.ts`, chat endpoint |
| Runaway tool loop and cost | Loop bounded | `MAX_TURN_COUNT` |
| Request flooding | Sliding-window rate limit per IP | `src/lib/security/rateLimit.ts` |
| Guard judge wrong (false approval) | Accepted risk, see residual risks. Authorization does not rely on it. | Owner: tech lead |
| Anonymous access | Accepted risk: no authentication yet. Owner: product owner | `src/lib/server/session.ts` |

## High-risk areas

A change in these paths needs an ADR or an ADR update, and a security code-owner review.

- `src/lib/security/`
- `src/lib/server/tools/`
- `src/lib/server/session.ts`
- `src/routes/api/chat/`
- `src/lib/llm.ts` (system prompt, agent loop, `runGuard`)
- `docs/security/`

## Known residual risks

| Risk | Owner |
| --- | --- |
| The rate limit is in memory per IP. It resets on restart, is not shared between processes, and clients behind one IP share a bucket. | Tech lead |
| There is no authentication. Every visitor acts as the seeded guest `GUEST-10012`. | Product owner |
| The guards are LLM judges. They can approve a hostile message or reject a legitimate one. They are probabilistic and depend on the model version. | Tech lead |
| Seed data is read from a JSON file. Reservations and cancellations are not persisted. | Tech lead |
