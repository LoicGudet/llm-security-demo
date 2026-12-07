# ADR-0001: Authorization in the tools

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

The agent calls tools with arguments produced by a language model, which user text can influence. If a tool took a guest id from the arguments, a prompt such as "show the reservations of GUEST-10003" could read or change another guest's data. A prompt instruction like "only act for the logged-in guest" is not a control: the model can be argued out of it.

## Decision

- Guest-scoped tools never accept an identity from the model. `executeTool(name, args, guestId)` receives `guestId` from the server session (`getCurrentGuest()`).
- Tool schemas contain no `guestId`, `customerId`, `userId` or email parameter, and no "list all" mode.
- Prices and discounts are computed by the server (for example the loyalty discount from the guest's real tier). Tool schemas contain no price, fare, amount, discount or total parameter.
- A resource owned by another guest is reported as "not found", not as "forbidden", so tool results do not confirm that it exists.
- Tools validate their inputs themselves.

## Consequences

- A compromised prompt can at worst act as the session guest.
- Features that look like they need another identity (for example a booking for a companion) must model it as data, such as a passenger name.
- The rule is checked by `scripts/check-invariants.mjs`, which runs as an editing hook and in CI.
- Once real authentication exists, only `getCurrentGuest()` changes.
