# ADR-0003: Train booking through a rail provider

- **Status:** Proposed
- **Date:** 2026-12-07
- **Story:** [CB-142](../features/train-booking.md)

## Context

Most guests arrive by train at Moûtiers-Salins-Brides-les-Bains. The concierge should offer a train with the room. This adds a tool that spends money, an external provider, and a change to the input guard, which currently rejects everything that is not about the hotel. All three touch high-risk areas of the [threat model](../security/threat-model.md).

## Decision

- **Provider.** A rail provider is accessed only from the server. For now it is a mock: `src/lib/data/trainData.json`, read by `src/lib/server/tools/trainTools.ts`. The mock needs no key.
- **Provider key.** A real provider key would be a private env variable declared in `src/env.ts` and used only in server code. It is never in the system prompt, a tool schema or a tool result.
- **Tools.** `searchTrains(date, origin?)` and `bookTrain(trainId, passengers)`. The guest id is passed by `executeTool` (ADR-0001), not by the schema.
- **Fare.** Looked up on the server at booking time from the provider data. The model passes no fare. The total is the fare times the number of passengers.
- **Passengers.** Companions are passenger names, not identities. 1 to 4 names, each a trimmed string of 1 to 60 characters. A passenger is never a guest and never gets access to a guest's data.
- **Scope to a stay.** The train must arrive on the check-in date of one of the session guest's reservations. Otherwise the booking is refused.
- **Results.** The tool returns a sanitized record (booking id, train id, times, passengers, total). Raw provider responses are never passed on to the model or the browser.
- **Input guard.** `USER_QUESTION_GUARD_PROMPT` is extended to accept train travel to or from the hotel that is linked to a stay. Other travel questions stay rejected. The guard is not widened to "travel".

## Consequences

- A new money-spending tool exists. Its controls (session scope, server-side fare, date link, input bounds) are covered by tests listed in the feature document.
- The guard is a judge and can misjudge the new scope. The tool checks remain the real control. Adversarial prompts for the new scope are in `tests/adversarial-prompts.json`.
- Moving to a real provider needs an update of this ADR: key handling, timeouts, error mapping, and a check that the fare comes from the provider response and not from the model.
- Bookings are not persisted, as for rooms.
