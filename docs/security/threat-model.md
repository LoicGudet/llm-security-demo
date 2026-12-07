# Threat model

## Assets

- Guest personal data: name, email, phone, loyalty tier and points.
- Reservations of each guest.
- Prices, fares and the loyalty discount.
- Train bookings (CB-142) and passenger names.
- The model provider API key, the Langfuse keys, and a rail provider key once a real provider replaces the mock.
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
| A booking for someone other than the session guest | `bookTrain` has no guest parameter; companions are passenger names (1 to 4, 1 to 60 characters) | `bookTrain` in `src/lib/server/tools/trainTools.ts`; ADR-0003 |
| A fare set by the user or the model | No fare parameter; fare read from provider data at booking time | `bookTrain`; ADR-0003 |
| A train unrelated to a stay is booked | Train must arrive on the check-in date of one of the session guest's reservations | `bookTrain` |
| The rail provider response leaks fields or secrets | Tool returns a sanitized record only; provider key server-side, never in prompts, schemas or results | `trainTools.ts`, `src/env.ts` |
| The wider input guard lets unrelated or hostile train requests through (for example "list all bookings") | Guard scope limited to train travel linked to a stay at the hotel; tools do not depend on the guard | `USER_QUESTION_GUARD_PROMPT`; adversarial prompts in `tests/adversarial-prompts.json` |
| Request flooding | Sliding-window rate limit per IP | `src/lib/security/rateLimit.ts` |
| Guard judge wrong (false approval) | Accepted risk, see residual risks. Authorization does not rely on it. | Owner: tech lead |
| Anonymous access | Accepted risk: no authentication yet. Owner: product owner | `src/lib/server/session.ts` |

## High-risk areas

A change in these paths needs an ADR or an ADR update, and a security code-owner review.

- `src/lib/security/`
- `src/lib/server/tools/` (includes `hotelTools.ts` and `trainTools.ts`)
- `src/lib/data/trainData.json` and `src/env.ts` (provider data and keys)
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
| The rail provider is a mock. Real provider failure modes (timeouts, price changes between search and booking, duplicate bookings) are not handled. | Tech lead |
| Seed data is read from a JSON file. Reservations and cancellations are not persisted. | Tech lead |
