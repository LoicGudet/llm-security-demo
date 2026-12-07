# ADR-0002: Guards always on

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

The concierge uses two LLM judges. The input guard checks the user message and the history before the agent runs. The output guard checks the final answer before it is returned. An earlier version had a switch to disable them for development. A switch that exists can be left on by mistake, and a judge that is optional is not a control.

## Decision

- Both guards run on every request. There is no configuration flag, environment variable or code path that skips them.
- A verdict that does not start with an explicit `APPROUVÉ` is a rejection (fail closed). This includes empty, malformed and `REJETÉ` answers.
- Guard prompts live in `src/lib/security/guards.ts`. They keep the `APPROUVÉ` / `REJETÉ : <reason>` contract.
- Changing a guard prompt needs a threat-model update and a review by a security code owner.

## Consequences

- Each request costs two extra model calls, plus latency.
- A judge is a model and can be wrong in both directions. It is one layer; authorization in the tools (ADR-0001) does not depend on it.
- Developers who need to work without a model use the mocked judge in the tests.
- A model failure or a malformed verdict rejects the request.
